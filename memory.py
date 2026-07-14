import os
import re
import json
import sqlite3
import datetime
import time
import streamlit as st
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage, BaseMessage

# ----------------- Manual Env Loader -----------------
# Solves potential dotenv and python-dotenv package naming/path resolution conflicts
def load_env_manually():
    if os.path.exists('.env'):
        with open('.env', 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    os.environ[key] = val

load_env_manually()

# ----------------- DB Initialization -----------------
def init_db():
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            memory_type TEXT NOT NULL,
            content TEXT NOT NULL,
            importance_score INTEGER NOT NULL DEFAULT 5,
            version INTEGER NOT NULL DEFAULT 1,
            is_pinned INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_used_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ----------------- Helper Functions -----------------
def tokenize(text: str) -> set[str]:
    """Tokenize text by lowering, splitting words, and filtering common stopwords."""
    if not text:
        return set()
    words = re.findall(r'\b\w+\b', text.lower())
    stopwords = {
        'a', 'an', 'the', 'and', 'or', 'but', 'is', 'am', 'are', 'was', 'were', 
        'to', 'for', 'of', 'in', 'on', 'at', 'with', 'by', 'i', 'you', 'he', 'she', 
        'it', 'we', 'they', 'my', 'your', 'his', 'her', 'their', 'our', 'what', 
        'which', 'how', 'who', 'this', 'that', 'these', 'those'
    }
    return {w for w in words if w not in stopwords}

# ----------------- Memory Retrieval -----------------
def retrieve_memory(user_id: str, query: str, limit: int = 5) -> list[dict]:
    """Retrieve relevant memories for the user using Jaccard overlap and importance ranking."""
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, content, importance_score FROM user_memories WHERE user_id = ? AND memory_type = 'fact'",
        (user_id,)
    )
    rows = cursor.fetchall()
    
    # Update last_used_at timestamp
    current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
    cursor.execute(
        "UPDATE user_memories SET last_used_at = ? WHERE user_id = ? AND memory_type = 'fact'",
        (current_time, user_id)
    )
    conn.commit()
    conn.close()
    
    query_tokens = tokenize(query)
    if not query_tokens:
        scored_memories = [(row, row[2] * 0.1) for row in rows]
    else:
        scored_memories = []
        for row in rows:
            content = row[1]
            importance = row[2]
            content_tokens = tokenize(content)
            
            overlap = len(query_tokens.intersection(content_tokens))
            union_len = len(query_tokens.union(content_tokens))
            jaccard = overlap / union_len if union_len > 0 else 0
            
            # Hybrid score: similarity (0-10) + priority boost based on importance (0.1 - 1.0)
            score = jaccard * 10 + (importance * 0.1)
            if overlap > 0:
                scored_memories.append((row, score))
        
        # Fallback to top important memories if no query token overlap occurs
        if not scored_memories:
            scored_memories = [(row, row[2] * 0.1) for row in rows]
            
    scored_memories.sort(key=lambda x: x[1], reverse=True)
    
    results = []
    for row, score in scored_memories[:limit]:
        results.append({
            "id": row[0],
            "content": row[1],
            "importance_score": row[2]
        })
    return results

# ----------------- Memory Extraction -----------------
def extract_and_store(user_id: str, messages: list[BaseMessage]):
    """Extract new facts/preferences from the recent exchange and update database."""
    if len(messages) < 2:
        return
        
    user_msg = messages[0].content
    assistant_msg = messages[1].content
    
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, content FROM user_memories WHERE user_id = ? AND memory_type = 'fact'", (user_id,))
    existing_facts = cursor.fetchall()
    
    existing_facts_str = "\n".join([f"- ID {fid}: {content}" for fid, content in existing_facts]) if existing_facts else "None"
    
    prompt = f"""You are a memory manager. Your task is to analyze the recent conversation turn and update the list of long-term facts/preferences about the user.

Existing Facts/Preferences:
{existing_facts_str}

Recent Conversation Turn:
User: {user_msg}
Assistant: {assistant_msg}

Analyze the conversation. You can perform three actions on the list of facts:
1. "add": Add a new fact/preference about the user (e.g. name, job, interests, preferences, location). Do not store temporary chat details, generic questions, or conversational fluff.
2. "update": Update an existing fact if it has changed (refer to its ID).
3. "delete": Delete an existing fact if it's no longer true or relevant (refer to its ID).

Extract only persistent, long-term facts.
Assign an importance score from 1 (very low) to 10 (very high) for each fact.

Respond ONLY with a JSON array of operations, with no other text, markdown formatting, or explanation.
Example Output:
[
  {{"action": "add", "content": "User's favorite color is blue.", "importance_score": 5}},
  {{"action": "update", "id": 2, "content": "User lives in Boston now.", "importance_score": 7}},
  {{"action": "delete", "id": 3}}
]
If no changes are needed, respond with []."""
    
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=api_key, temperature=0.0, max_retries=6)
        
        # Exponential backoff retry loop for 429 rate limits
        max_retries = 3
        retry_delay = 5
        for attempt in range(max_retries):
            try:
                response = llm.invoke([HumanMessage(content=prompt)])
                response_text = response.content.strip()
                break
            except Exception as ex:
                if "429" in str(ex) and attempt < max_retries - 1:
                    print(f"Rate limited in extract_and_store. Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                    time.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    raise ex
        
        # Strip code block decorators if returned
        if response_text.startswith("```"):
            lines = response_text.splitlines()
            if lines[0].startswith("```json"):
                response_text = "\n".join(lines[1:-1]).strip()
            elif lines[0].startswith("```"):
                response_text = "\n".join(lines[1:-1]).strip()
                
        ops = json.loads(response_text)
        current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
        
        for op in ops:
            action = op.get("action")
            if action == "add":
                cursor.execute(
                    "INSERT INTO user_memories (user_id, memory_type, content, importance_score, version, is_pinned, created_at, updated_at, last_used_at) VALUES (?, 'fact', ?, ?, 1, 0, ?, ?, ?)",
                    (user_id, op["content"], op.get("importance_score", 5), current_time, current_time, current_time)
                )
            elif action == "update" and "id" in op:
                cursor.execute(
                    "UPDATE user_memories SET content = ?, importance_score = ?, version = version + 1, updated_at = ? WHERE id = ? AND user_id = ?",
                    (op["content"], op.get("importance_score", 5), current_time, op["id"], user_id)
                )
            elif action == "delete" and "id" in op:
                cursor.execute(
                    "DELETE FROM user_memories WHERE id = ? AND user_id = ?",
                    (op["id"], user_id)
                )
        conn.commit()
    except Exception as e:
        print("Error in extract_and_store:", e)
    finally:
        conn.close()

# ----------------- Memory Summarization -----------------
def summarize_memory(user_id: str, messages: list[BaseMessage]):
    """Update running conversation summary incorporating the latest turn."""
    if len(messages) < 2:
        return
        
    user_msg = messages[0].content
    assistant_msg = messages[1].content
    
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, content FROM user_memories WHERE user_id = ? AND memory_type = 'summary'", (user_id,))
    existing_summary = cursor.fetchone()
    
    prev_summary = existing_summary[1] if existing_summary else "No summary yet."
    
    prompt = f"""You are a conversation summarizer. Your task is to update the conversation summary incorporating the latest turn.

Previous Summary:
{prev_summary}

Recent Conversation Turn:
User: {user_msg}
Assistant: {assistant_msg}

Provide an updated, concise summary in bullet points. Focus on key achievements, topics discussed, and user intentions. Keep it clear and under 250 words.
Do not include any greeting, conversational filler, or introductory phrases. Return only the summary text."""
    
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=api_key, temperature=0.0, max_retries=6)
        
        # Exponential backoff retry loop for 429 rate limits
        max_retries = 3
        retry_delay = 5
        for attempt in range(max_retries):
            try:
                response = llm.invoke([HumanMessage(content=prompt)])
                new_summary = response.content.strip()
                break
            except Exception as ex:
                if "429" in str(ex) and attempt < max_retries - 1:
                    print(f"Rate limited in summarize_memory. Retrying in {retry_delay}s... (Attempt {attempt+1}/{max_retries})")
                    time.sleep(retry_delay)
                    retry_delay *= 2
                else:
                    raise ex
        
        current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
        if existing_summary:
            cursor.execute(
                "UPDATE user_memories SET content = ?, version = version + 1, updated_at = ? WHERE id = ? AND user_id = ?",
                (new_summary, current_time, existing_summary[0], user_id)
            )
        else:
            cursor.execute(
                "INSERT INTO user_memories (user_id, memory_type, content, importance_score, version, is_pinned, created_at, updated_at, last_used_at) VALUES (?, 'summary', ?, 10, 1, 0, ?, ?, ?)",
                (user_id, new_summary, current_time, current_time, current_time)
            )
        conn.commit()
    except Exception as e:
        print("Error in summarize_memory:", e)
    finally:
        conn.close()

# ----------------- Streamlit Dashboard -----------------
def render_memory_dashboard(user_id: str):
    """Render memory dashboard inside a Streamlit tab."""
    st.write(f"### Memory Profile for Session: `{user_id}`")
    
    conn = sqlite3.connect('chatbot.db')
    cursor = conn.cursor()
    
    # 1. Fetch summary
    cursor.execute("SELECT content FROM user_memories WHERE user_id = ? AND memory_type = 'summary'", (user_id,))
    summary_row = cursor.fetchone()
    summary = summary_row[0] if summary_row else "No summary generated yet."
    
    st.markdown("#### 📝 Session Summary")
    st.info(summary)
    
    # 2. Fetch facts
    cursor.execute(
        "SELECT id, content, importance_score, created_at FROM user_memories "
        "WHERE user_id = ? AND memory_type = 'fact' "
        "ORDER BY importance_score DESC, created_at DESC", 
        (user_id,)
    )
    facts = cursor.fetchall()
    
    st.markdown("#### 💡 User Facts & Preferences")
    if not facts:
        st.write("No facts extracted yet. Start chatting to build the memory profile!")
    else:
        for fid, content, score, created in facts:
            col1, col2 = st.columns([0.85, 0.15])
            with col1:
                st.markdown(f"**Score: {score}/10** | {content}")
            with col2:
                # Unique key using button ID
                if st.button("🗑️", key=f"del_{fid}"):
                    conn_del = sqlite3.connect('chatbot.db')
                    c_del = conn_del.cursor()
                    c_del.execute("DELETE FROM user_memories WHERE id = ?", (fid,))
                    conn_del.commit()
                    conn_del.close()
                    st.success("Fact deleted!")
                    st.rerun()
                    
    # 3. Add manual fact
    with st.expander("➕ Add Custom Memory"):
        with st.form("add_memory_form", clear_on_submit=True):
            new_fact = st.text_input("Fact/Preference details:")
            importance = st.slider("Importance Score", 1, 10, 5)
            submitted = st.form_submit_button("Save Memory")
            if submitted and new_fact:
                current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO user_memories (user_id, memory_type, content, importance_score, version, is_pinned, created_at, updated_at, last_used_at) VALUES (?, 'fact', ?, ?, 1, 0, ?, ?, ?)",
                    (user_id, new_fact, importance, current_time, current_time, current_time)
                )
                conn.commit()
                st.success("Custom fact saved!")
                st.rerun()
                
    conn.close()
