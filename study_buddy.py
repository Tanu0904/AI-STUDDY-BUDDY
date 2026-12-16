import os, io, re, hashlib, sqlite3, json
from pathlib import Path
import numpy as np
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

DB=Path(__file__).with_name("study_buddy.sqlite3")
MODEL=os.getenv("EMBEDDING_MODEL","").strip() or "sentence-transformers/all-MiniLM-L6-v2"
CHUNK=500
OVERLAP=50

def db():
    c=sqlite3.connect(DB)
    c.row_factory=sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS docs(
        id INTEGER PRIMARY KEY, subject TEXT, filename TEXT, digest TEXT,
        UNIQUE(subject,digest))""")
    c.execute("""CREATE TABLE IF NOT EXISTS chunks(
        id INTEGER PRIMARY KEY, doc_id INTEGER, subject TEXT, filename TEXT,
        page INTEGER, text TEXT, vector BLOB)""")
    c.commit()
    return c

class StudyBuddy:
    def __init__(self):
        try:
            self.model=SentenceTransformer(MODEL,local_files_only=True)
        except Exception:
            self.model=SentenceTransformer(MODEL)
        db().close()

    def extract(self,name,data):
        lower=name.lower()
        if lower.endswith(".pdf"):
            reader=PdfReader(io.BytesIO(data))
            return [(i+1,p.extract_text() or "") for i,p in enumerate(reader.pages)]
        if lower.endswith(".txt"):
            return [(1,data.decode("utf-8",errors="replace"))]
        if lower.endswith((".srt",".vtt")):
            raw=data.decode("utf-8",errors="replace")
            return [(1,clean_subtitle_text(raw))]
        raise ValueError("Supported formats: PDF, TXT, SRT, and VTT.")

    def chunks(self,text):
        tok=self.model.tokenizer
        ids=tok.encode(text,add_special_tokens=False)
        step=CHUNK-OVERLAP
        out=[]
        for start in range(0,len(ids),step):
            s=tok.decode(ids[start:start+CHUNK],skip_special_tokens=True).strip()
            if len(s)>=20: out.append(s)
            if start+CHUNK>=len(ids): break
        return out

    def ingest(self,name,data,subject):
        digest=hashlib.sha256(data).hexdigest()
        passages=[]
        for page,text in self.extract(name,data):
            for part in self.chunks(text):
                passages.append((page,part))
        if not passages: raise ValueError("No selectable text found; scanned PDFs need OCR.")
        vecs=self.model.encode([x[1] for x in passages],normalize_embeddings=True,convert_to_numpy=True)
        c=db()
        try:
            cur=c.execute("INSERT OR IGNORE INTO docs(subject,filename,digest) VALUES(?,?,?)",(subject,name,digest))
            if cur.rowcount==0: return 0
            doc_id=cur.lastrowid
            for (page,text),vec in zip(passages,vecs):
                c.execute("INSERT INTO chunks(doc_id,subject,filename,page,text,vector) VALUES(?,?,?,?,?,?)",
                    (doc_id,subject,name,page,text,np.asarray(vec,dtype=np.float32).tobytes()))
            c.commit()
            return len(passages)
        finally: c.close()

    def embed(self,text):
        return self.model.encode([text],normalize_embeddings=True,convert_to_numpy=True)[0].astype(np.float32)

def subjects():
    c=db()
    try: return [r[0] for r in c.execute("SELECT DISTINCT subject FROM docs ORDER BY subject")]
    finally: c.close()

def documents(subject):
    c=db()
    try:
        rows=c.execute("""SELECT d.filename,COUNT(ch.id) chunks FROM docs d
            LEFT JOIN chunks ch ON ch.doc_id=d.id WHERE d.subject=?
            GROUP BY d.id ORDER BY d.id DESC""",(subject,)).fetchall()
        return [dict(r) for r in rows]
    finally: c.close()

def retrieve(engine,subject,question,k=4,threshold=.20):
    q=engine.embed(question)
    c=db()
    try: rows=c.execute("SELECT filename,page,text,vector FROM chunks WHERE subject=?",(subject,)).fetchall()
    finally: c.close()
    ranked=[]
    for r in rows:
        v=np.frombuffer(r["vector"],dtype=np.float32)
        score=float(np.dot(q,v)) # normalized vectors => dot product is cosine similarity
        if score>=threshold:
            ranked.append({"filename":r["filename"],"page":r["page"],"text":r["text"],"score":score})
    return sorted(ranked,key=lambda x:x["score"],reverse=True)[:k]


def retrieve_for_quiz(engine, subject, topic="", limit=24):
    """
    For a topic-specific quiz, use semantic retrieval with a relaxed threshold.
    For a general subject quiz, sample passages across the whole subject instead
    of searching with a generic phrase such as 'Important concepts in UHV'.
    """
    topic = (topic or "").strip()
    if topic:
        matches = retrieve(engine, subject, topic, k=limit, threshold=0.05)
        if matches:
            return matches

    c = db()
    try:
        rows = c.execute(
            "SELECT filename, page, text, vector FROM chunks "
            "WHERE subject=? ORDER BY id",
            (subject,)
        ).fetchall()
    finally:
        c.close()

    if not rows:
        return []

    # Select evenly distributed passages so a general quiz covers the document,
    # rather than repeatedly using only the first pages.
    count = min(limit, len(rows))
    if count == 1:
        indices = [0]
    else:
        indices = sorted(set(
            round(i * (len(rows) - 1) / (count - 1))
            for i in range(count)
        ))

    return [
        {
            "filename": rows[i]["filename"],
            "page": rows[i]["page"],
            "text": rows[i]["text"],
            "score": 1.0
        }
        for i in indices
    ]

def context(passages):
    return "\n\n".join(f"[{p['filename']}, page {p['page']}]\n{p['text']}" for p in passages)

def generate(prompt):
    key=os.getenv("GEMINI_API_KEY","").strip()
    if not key: return None
    try:
        from google import genai
        client=genai.Client(api_key=key)
        model=os.getenv("GEMINI_MODEL","").strip() or "gemini-3.5-flash-lite"
        return client.models.generate_content(model=model,contents=prompt).text
    except Exception:
        return None

def ask_llm(question,passages):
    prompt=f"""Answer the student's question using ONLY the source passages. If unsupported, say the notes do not contain the answer. Explain clearly and do not invent facts. Mention source file and page.
QUESTION: {question}
PASSAGES:
{context(passages)}"""
    text=generate(prompt)
    if text: return text,"llm"
    return "### Retrieved evidence from your notes\n\n"+"\n\n".join(
        f"**{p['filename']} — page {p['page']}**\n\n{p['text']}" for p in passages),"fallback"


def generate_mcq_quiz(topic, passages, count=5, difficulty="Mixed", question_style="Mixed"):
    """
    Generate an interactive, concept-focused MCQ quiz grounded in retrieved notes.
    Returns (quiz_dict, error_message). It deliberately does not fabricate a
    low-quality extractive quiz when an LLM key is unavailable.
    """
    if not os.getenv("GEMINI_API_KEY", "").strip():
        return None, (
            "A Gemini API key is not configured. The previous extractive fallback "
            "only copied sentences from the PDF, which is why the questions were poor. "
            "Configure GEMINI_API_KEY in your .env file to enable conceptual, "
            "understanding-based and application-based MCQs."
        )

    source_blocks = []
    for i, p in enumerate(passages, 1):
        source_blocks.append(
            f"[S{i}] File: {p['filename']} | Page: {p['page']}\n{p['text']}"
        )
    source_text = "\n\n".join(source_blocks)

    prompt = f"""
You are an experienced university-level question setter. Create exactly {count}
high-quality multiple-choice questions for the subject/topic: "{topic}".

DIFFICULTY: {difficulty}
QUESTION STYLE: {question_style}

Use the source notes as the factual authority. Do NOT copy a full sentence or
paragraph from the notes and use it as an answer option. Transform the material
into clear questions that test understanding.

Question quality requirements:
1. Include a useful mix of conceptual understanding, interpretation and
   application/scenario questions when QUESTION STYLE is Mixed.
2. Questions must be self-contained, specific and understandable to an
   undergraduate student.
3. Each question must have exactly four concise options, A, B, C and D.
4. There must be exactly one defensibly correct answer.
5. Distractors must be plausible misconceptions related to the topic, not
   silly options such as "the notes state the opposite" or "none of the above".
6. Avoid answer options that are copied verbatim as long passages.
7. Do not ask the same concept more than once.
8. The correct answer and explanation must be supported by the source notes.
9. For an application question, create a short realistic situation and ask
   which concept/principle applies. Do not introduce unsupported theory.
10. If the notes do not contain enough material for {count} good questions,
    return fewer high-quality questions rather than inventing content.
11. Provide a concise explanation for why the correct option is right.
12. Include the source IDs (for example ["S1"]) that support each answer.

Return ONLY valid JSON in this exact structure:
{{
  "title": "Quiz title",
  "questions": [
    {{
      "question": "Question text",
      "options": {{
        "A": "Option A",
        "B": "Option B",
        "C": "Option C",
        "D": "Option D"
      }},
      "correct_answer": "B",
      "explanation": "Short explanation grounded in the notes.",
      "source_ids": ["S1"],
      "skill": "Conceptual understanding"
    }}
  ]
}}

SOURCE NOTES:
{source_text}
"""

    try:
        from google import genai
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY").strip())
        model_name = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )
        raw = (getattr(response, "text", None) or "").strip()
        if not raw:
            return None, "The AI model returned an empty response. Try again or check the selected Gemini model."
        # Be tolerant if a provider wraps JSON in Markdown fences despite JSON mode.
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
        data = json.loads(raw)
        questions = data.get("questions", [])
        valid = []
        for item in questions:
            options = item.get("options", {})
            answer = str(item.get("correct_answer", "")).strip().upper()
            if (
                item.get("question")
                and all(k in options and str(options[k]).strip() for k in ["A", "B", "C", "D"])
                and answer in ["A", "B", "C", "D"]
                and item.get("explanation")
            ):
                item["correct_answer"] = answer
                valid.append(item)
        if not valid:
            return None, "The AI response did not contain valid MCQs. Please generate the quiz again."
        data["questions"] = valid[:count]
        data["mode"] = "ai"
        return data, None
    except Exception as exc:
        return None, (
            "Quiz generation failed. Check your Gemini API key, internet connection "
            f"and model name in .env. Technical detail: {type(exc).__name__}: {exc}"
        )

def make_study_material(kind,topic,passages,count):
    if kind=="mcq":
        task=f"Create up to {count} multiple-choice questions about {topic or 'the key concepts'}. Four options A-D, exactly one correct answer, answer key and short explanation."
    else:
        task=f"Create up to {count} question-answer flashcards about {topic or 'the key concepts'} for active recall."
    prompt=f"""Use ONLY these study passages. Do not invent facts. If there is not enough evidence, create fewer items.
{task}
PASSAGES:
{context(passages)}"""
    text=generate(prompt)
    if text: return text,"llm"
    sentences=[]
    for p in passages:
        sentences += [s.strip() for s in re.split(r"(?<=[.!?])\s+",p["text"]) if len(s.split())>=8]
    if not sentences: return "Not enough complete text in retrieved passages to create study material.","fallback"
    lines=[]
    if kind=="mcq":
        lines.append("### Extractive practice questions")
        for i,s in enumerate(sentences[:count],1):
            lines += [f"**Q{i}. Which statement is directly supported by the notes?**",f"A. {s}","B. The notes state the opposite.","C. The notes do not discuss this.","D. None of the above.","**Answer: A.** The option reproduces a statement from the notes."]
    else:
        lines.append("### Extractive revision flashcards")
        for i,s in enumerate(sentences[:count],1):
            lines += [f"**Card {i} — Question:** What key point is stated in the notes?",f"**Answer:** {s}"]
    return "\n\n".join(lines),"fallback"


def clean_subtitle_text(raw):
    """Strip SRT/VTT timestamps, cue indices, and inline tags from lecture subtitles."""
    lines = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.upper().startswith(("WEBVTT", "KIND:", "LANGUAGE:")):
            continue
        if re.fullmatch(r"\d+", s):
            continue
        if re.match(r"\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->", s):
            continue
        s = re.sub(r"<[^>]+>", "", s).strip()
        if s and (not lines or lines[-1] != s):
            lines.append(s)
    return " ".join(lines)


def extract_youtube_id(url):
    """Extract an 11-character YouTube video ID from common watch/share/live URLs."""
    url = (url or "").strip()
    patterns = [
        r"(?:v=|/v/|/embed/|/shorts/|/live/|youtu\.be/)([A-Za-z0-9_-]{11})",
        r"^([A-Za-z0-9_-]{11})$",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def fetch_youtube_transcript(url):
    """Try fetching a YouTube lecture transcript if youtube-transcript-api is available."""
    vid = extract_youtube_id(url)
    if not vid:
        return None, "Please enter a valid YouTube lecture link (e.g. https://www.youtube.com/watch?v=...)."
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        if hasattr(api, "list"):
            transcript_list = api.list(vid)
            preferred = ["en", "en-US", "en-GB", "en-IN", "hi"]
            chosen = None
            try:
                chosen = transcript_list.find_transcript(preferred)
            except Exception:
                available = list(transcript_list)
                if available:
                    chosen = available[0]
            if chosen is None:
                return None, "No transcript or captions were found for this video."
            fetched = chosen.fetch()
            text = " ".join(
                getattr(seg, "text", seg.get("text", "") if isinstance(seg, dict) else "")
                for seg in fetched
            ).strip()
        elif hasattr(api, "fetch"):
            fetched = api.fetch(vid, languages=["en", "en-US", "en-GB", "en-IN", "hi"])
            text = " ".join(getattr(seg, "text", "") for seg in fetched).strip()
        else:
            fetched = YouTubeTranscriptApi.get_transcript(vid, languages=["en", "en-US", "en-GB", "en-IN", "hi"])
            text = " ".join(seg.get("text", "") for seg in fetched).strip()
        if text:
            return text, None
        return None, "No transcript text was found for this video."
    except ImportError:
        return None, (
            "Automatic YouTube transcript fetching requires `youtube-transcript-api`. "
            "You can paste the lecture transcript/captions below or upload a `.txt`/`.srt`/`.vtt` file."
        )
    except Exception as exc:
        return None, (
            f"Could not fetch transcript automatically ({type(exc).__name__}). "
            "Paste the lecture transcript or upload a `.txt`/`.srt`/`.vtt` file below."
        )


def _split_sentences(text):
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+|\n+", cleaned)
    return [p.strip() for p in parts if len(p.split()) >= 5]


def _local_lecture_bundle(lecture_text, title, num_cards, num_questions):
    sentences = _split_sentences(lecture_text)
    if not sentences:
        sentences = [lecture_text.strip()] if lecture_text.strip() else ["No lecture text provided."]

    summary_sents = sentences[:3]
    summary = " ".join(summary_sents)
    takeaways = sentences[:5]

    short_notes = [f"### {title} — Short Notes"]
    for idx, sent in enumerate(sentences[:10], 1):
        short_notes.append(f"- **Point {idx}:** {sent}")

    flashcards = []
    for idx, sent in enumerate(sentences[:num_cards], 1):
        def_match = re.match(r"^([A-Za-z0-9\s\-]{3,45}?)\s+(?:is|are|refers to|means|defined as)\s+(.+)$", sent, re.I)
        if def_match:
            term = def_match.group(1).strip()
            q = f"What is {term}?"
            a = sent
        else:
            words = [w.strip(",.;:()[]{}") for w in sent.split() if len(w.strip(",.;:()[]{}")) > 4]
            focus = words[0] if words else f"Concept {idx}"
            q = f"What key idea about '{focus}' was covered in the lecture?"
            a = sent
        flashcards.append({"question": q, "answer": a, "tag": f"Card {idx}"})

    questions = []
    pool = sentences[:]
    for idx, sent in enumerate(sentences[:num_questions]):
        distractors = [s for j, s in enumerate(pool) if j != idx]
        while len(distractors) < 3:
            distractors.append("This topic was not covered in the lecture segment.")
        opts = [sent, distractors[0], distractors[1], distractors[2]]
        shift = idx % 4
        rotated = opts[-shift:] + opts[:-shift] if shift else opts
        letters = ["A", "B", "C", "D"]
        correct_letter = letters[rotated.index(sent)]
        questions.append({
            "question": f"According to the lecture '{title}', which statement is accurate?",
            "options": dict(zip(letters, rotated)),
            "correct_answer": correct_letter,
            "explanation": f"Directly stated in the lecture: {sent}",
            "skill": "Lecture comprehension",
        })

    return {
        "title": title,
        "summary": summary,
        "key_takeaways": takeaways,
        "short_notes": "\n".join(short_notes),
        "flashcards": flashcards,
        "quiz": {
            "title": f"{title} — Quick Quiz",
            "questions": questions,
        },
        "mode": "local",
    }


def convert_lecture_text(text, target_language="English"):
    """Convert/translate lecture text into clean Hinglish (Roman script) or English using Gemini."""
    cleaned = (text or "").strip()
    if len(cleaned) < 10:
        return None, "Please enter or fetch some lecture text first."

    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None, "GEMINI_API_KEY is required in .env for Hinglish conversion and English translation."

    if target_language == "Hinglish":
        instruction = (
            "Convert the following lecture transcript into clean, natural Hinglish "
            "(Hindi written in Roman/English letters mixed with English technical terms, e.g. "
            "'Hi everyone, aaj hum Python ke important concepts seekhenge'). "
            "Remove filler tags like [संगीत] or [Music]. Keep all technical terms, names, and examples accurate. "
            "Return ONLY the converted Hinglish text, without extra commentary."
        )
    else:
        instruction = (
            "Translate the following lecture transcript into clear, simple, natural English. "
            "Remove filler tags like [संगीत] or [Music]. Keep all technical terms, names, and examples accurate. "
            "Return ONLY the translated English text, without extra commentary."
        )

    try:
        from google import genai
        client = genai.Client(api_key=key)
        model_name = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
        response = client.models.generate_content(
            model=model_name,
            contents=f"{instruction}\n\nTEXT:\n{cleaned[:24000]}",
        )
        out = (getattr(response, "text", None) or "").strip()
        if not out:
            return None, "Could not convert text (empty response from Gemini)."
        return out, None
    except Exception as exc:
        return None, f"Conversion failed ({type(exc).__name__}): {exc}"


def generate_lecture_bundle(
    lecture_text,
    title="Live Class Lecture",
    num_cards=6,
    num_questions=5,
    difficulty="Mixed",
    output_language="English",
):
    """
    Generate Short Notes, Summary, Flashcards, and an MCQ Quiz from live class
    or video lecture text. Uses Gemini when configured, with a smart local fallback.
    Returns (bundle_dict, warning_message_or_None).
    """
    lecture_text = (lecture_text or "").strip()
    title = (title or "Live Class Lecture").strip()
    if len(lecture_text) < 20:
        return None, "Please provide at least a few sentences of lecture notes or transcript."

    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        bundle = _local_lecture_bundle(lecture_text, title, num_cards, num_questions)
        return bundle, "Running in local Study Buddy mode (add GEMINI_API_KEY in .env for deeper AI synthesis)."

    lang_rule = {
        "English": "Write ALL outputs (summary, key_takeaways, short_notes, flashcards, quiz) in clear, simple English.",
        "Hinglish": "Write ALL outputs (summary, key_takeaways, short_notes, flashcards, quiz) in easy, natural Hinglish (Roman script Hindi + English technical terms, no Devanagari).",
        "Same as lecture": "Write ALL outputs in the same language as the lecture content.",
    }.get(output_language, "Write ALL outputs in clear, simple English.")

    prompt = f"""
You are Study Buddy, a friendly AI tutor who explains concepts in a very simple, beginner-friendly way.
A student shared notes/transcript from a live class or video lecture titled "{title}".

{lang_rule}
Ignore filler tags like [Music] or [संगीत]. Use ONLY facts supported by the lecture text below.

Generate a simplified, easy-to-revise study pack in valid JSON with:
1. "summary": A simple 3-4 sentence overview in plain words.
2. "key_takeaways": An array of 4-5 short, punchy takeaway strings (1 sentence each).
3. "short_notes": Clean, simplified Markdown short notes using `##` headings, short bullet points, simple definitions, and 1-line examples. Avoid long paragraphs.
4. "flashcards": Exactly {num_cards} simple active-recall flashcards, each with:
   - "question": short, direct question
   - "answer": crisp 1-2 sentence answer
   - "tag": short topic label (1-3 words)
5. "quiz": An object with "title" and "questions" (exactly {num_questions} {difficulty}-difficulty MCQs). Each question must be clear and unambiguous, with:
   - "question": clear, concise question
   - "options": {{"A": "...", "B": "...", "C": "...", "D": "..."}} (short, distinct choices)
   - "correct_answer": "A" | "B" | "C" | "D"
   - "explanation": simple 1-2 sentence explanation grounded in the lecture
   - "skill": e.g. "Concept check" or "Practical use"

LECTURE CONTENT:
{lecture_text[:18000]}
"""
    try:
        from google import genai
        client = genai.Client(api_key=key)
        model_name = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        raw = (getattr(response, "text", None) or "").strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
        data = json.loads(raw)

        valid_qs = []
        for item in data.get("quiz", {}).get("questions", []):
            opts = item.get("options", {})
            ans = str(item.get("correct_answer", "")).strip().upper()
            if (
                item.get("question")
                and all(k in opts and str(opts[k]).strip() for k in ["A", "B", "C", "D"])
                and ans in ["A", "B", "C", "D"]
                and item.get("explanation")
            ):
                item["correct_answer"] = ans
                valid_qs.append(item)

        cards = [
            {
                "question": c.get("question", "").strip(),
                "answer": c.get("answer", "").strip(),
                "tag": c.get("tag", f"Card {i}"),
            }
            for i, c in enumerate(data.get("flashcards", []), 1)
            if c.get("question") and c.get("answer")
        ]

        if not valid_qs or not cards or not data.get("short_notes"):
            raise ValueError("Incomplete AI lecture bundle returned.")

        return {
            "title": title,
            "summary": data.get("summary", ""),
            "key_takeaways": data.get("key_takeaways", []),
            "short_notes": data.get("short_notes", ""),
            "flashcards": cards[:num_cards],
            "quiz": {
                "title": data.get("quiz", {}).get("title") or f"{title} — Study Buddy Quiz",
                "questions": valid_qs[:num_questions],
            },
            "mode": "ai",
        }, None
    except Exception as exc:
        bundle = _local_lecture_bundle(lecture_text, title, num_cards, num_questions)
        return bundle, f"Gemini unavailable ({type(exc).__name__}); generated using local Study Buddy mode."
