# Chatbot in LangGraph & Streamlit (Gemini Powered)

A modular, state-of-the-art chatbot system built using Python, **LangGraph** for workflow orchestration, **Streamlit** for premium frontends, and **Google Gemini API** (`gemini-2.5-flash`) for LLM operations.

---

## 🏗️ Architecture

The system follows a modular architecture separating Streamlit UI interfaces (frontends) from LangGraph state machines (backends).

```mermaid
graph TD
    subgraph Streamlit Frontend Layer
        UI_Base[streamlit_frontend.py]
        UI_DB[streamlit_frontend_database.py]
        UI_Tool[streamlit_frontend_tool.py]
        UI_MCP[streamlit_frontend_mcp.py]
        UI_RAG[streamlit_rag_frontend.py]
        UI_Stream[streamlit_frontend_streaming.py]
        UI_Thread[streamlit_frontend_threading.py]
    end

    subgraph LangGraph Backend Layer
        B_Base[langgraph_backend.py]
        B_DB[langgraph_database_backend.py]
        B_Tool[langgraph_tool_backend.py]
        B_MCP[langgraph_mcp_backend.py]
        B_RAG[langgraph_rag_backend.py]
    end

    subgraph LLM & Integrations Layer
        LLM[Google Gemini API <br> gemini-2.5-flash]
        EMB[OpenAI Embeddings]
        DB[SQLite / SQLite Saver]
        MCP[MultiServerMCPClient]
        FAISS[FAISS Vector Store]
    end

    %% Frontend to Backend Connections
    UI_Base --> B_Base
    UI_DB --> B_DB
    UI_Tool --> B_Tool
    UI_MCP --> B_MCP
    UI_RAG --> B_RAG
    UI_Stream --> B_Base
    UI_Thread --> B_Tool

    %% Backend Connections
    B_Base --> LLM
    B_DB --> LLM
    B_DB --> DB
    
    B_Tool --> LLM
    B_Tool --> DB
    B_Tool --> DDG[DuckDuckGo Search]
    B_Tool --> CALC[Calculator Tool]
    
    B_MCP --> LLM
    B_MCP --> DB
    B_MCP --> MCP
    
    B_RAG --> LLM
    B_RAG --> EMB
    B_RAG --> FAISS
    B_RAG --> DB
```

### Architectural Breakdown

1. **State Orchestration (LangGraph):**
   * Workflows are structured as cyclic graphs using `StateGraph`.
   * Nodes define step executions (such as LLM generation and tool execution).
   * Conditional edges decide path progression (e.g., routing to `tools` or ending a conversation state).
2. **LLM Provider (Google Gemini):**
   * Uses `ChatGoogleGenerativeAI` from the `langchain-google-genai` package for high-speed, cost-effective tool calling and streaming.
3. **Memory & Persistence:**
   * Utilizes `SqliteSaver` and `AsyncSqliteSaver` checkpointers to persist chat sessions (threads) across app restarts in a local `chatbot.db` database.
4. **Retrieval-Augmented Generation (RAG):**
   * Parses uploaded PDFs, chunks texts using `RecursiveCharacterTextSplitter`, stores embeddings in a `FAISS` vector store, and runs semantic search retrieval to ground replies.
5. **Model Context Protocol (MCP):**
   * Connects to external servers using `MultiServerMCPClient` to dynamically expose services like math engines or expense logs to the LLM agent.

---

## 🛠️ Tech Stack

* **Orchestration:** LangGraph, LangChain Core
* **LLM API:** Google Gemini API (`gemini-2.5-flash`)
* **Vector Store & Embeddings:** FAISS, OpenAI Embeddings (`text-embedding-3-small`)
* **Database:** SQLite
* **Frontend:** Streamlit
* **Dependencies Manager:** pip (see `requirements.txt`)

---

## 🚀 Getting Started

### 1. Prerequisites
Ensure you have Python 3.10+ installed.

### 2. Environment Setup
Create a `.env` file in the root directory:
```env
GOOGLE_API_KEY="your-google-api-key-here"
OPENAI_API_KEY="your-openai-api-key-here" # Required for RAG Embeddings

# Optional LangSmith Tracing
LANGCHAIN_TRACING_V2=true
LANGCHAIN_ENDPOINT='https://api.smith.langchain.com'
LANGCHAIN_API_KEY='your-langsmith-key'
LANGCHAIN_PROJECT='langsmith-chatbot-in-langgraph'
```

### 3. Installation
Activate your virtual environment and install the required dependencies:
```bash
# Windows
.\MYvenv\Scripts\activate
pip install -r requirements.txt
```

### 4. Running the Chatbots

Run any of the frontends using Streamlit:

* **Basic Chatbot:**
  ```bash
  streamlit run streamlit_frontend.py
  ```
* **Persistent DB Chatbot:**
  ```bash
  streamlit run streamlit_frontend_database.py
  ```
* **Tool Calling Chatbot (DuckDuckGo + Calculator + Stock API):**
  ```bash
  streamlit run streamlit_frontend_tool.py
  ```
* **MCP Integration Chatbot:**
  ```bash
  streamlit run streamlit_frontend_mcp.py
  ```
* **PDF RAG Chatbot:**
  ```bash
  streamlit run streamlit_rag_frontend.py
  ```
* **Streaming Chatbot:**
  ```bash
  streamlit run streamlit_frontend_streaming.py
  ```
* **Multi-threaded Background Chatbot:**
  ```bash
  streamlit run streamlit_frontend_threading.py
  ```
