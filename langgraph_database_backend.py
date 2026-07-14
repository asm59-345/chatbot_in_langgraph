from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from memory import retrieve_memory
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_core.tools import tool
from dotenv import load_dotenv
import sqlite3
import requests
import re
from duckduckgo_search import DDGS

# Load env variables and instantiate LLM
load_dotenv()
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", max_retries=6)

# ----------------- Tools Definition -----------------

def search_wikipedia_image(title: str) -> str:
    """Fetch original image URL from Wikipedia given a page title."""
    try:
        url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "prop": "pageimages",
            "format": "json",
            "piprop": "original",
            "titles": title,
            "redirects": 1
        }
        res = requests.get(url, params=params, headers={'User-Agent': 'ChatbotMemoryApp/1.0 (contact@example.com)'}).json()
        pages = res.get("query", {}).get("pages", {})
        for pid, pdata in pages.items():
            if "original" in pdata:
                return pdata["original"]["source"]
    except Exception as e:
        print("Wikipedia image fetch error:", e)
    return None

@tool
def web_search(query: str) -> str:
    """Search the web for the latest information on a topic and retrieve website references."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
            if not results:
                return "No search results found."
            formatted = []
            for r in results:
                formatted.append(f"Title: {r['title']}\nSnippet: {r['body']}\nURL: {r['href']}\n")
            return "\n".join(formatted)
    except Exception as e:
        try:
            from langchain_community.tools import DuckDuckGoSearchRun
            search = DuckDuckGoSearchRun()
            return search.run(query)
        except Exception as e2:
            return f"Search failed: {e2}"

@tool
def search_images(query: str) -> list[str]:
    """Search the web for images and photos related to the query. Returns a list of image URLs."""
    urls = []
    
    # 1. Wikipedia API (Stable, rate-limit free)
    try:
        search_url = "https://en.wikipedia.org/w/api.php"
        search_params = {
            "action": "opensearch",
            "search": query,
            "limit": 3,
            "namespace": 0,
            "format": "json"
        }
        search_res = requests.get(search_url, params=search_params, headers={'User-Agent': 'ChatbotMemoryApp/1.0 (contact@example.com)'}).json()
        if len(search_res) > 1 and search_res[1]:
            for title in search_res[1]:
                img_url = search_wikipedia_image(title)
                if img_url and img_url not in urls:
                    urls.append(img_url)
    except Exception as e:
        print("Wikipedia image search error:", e)
        
    # 2. DuckDuckGo Image Search
    try:
        with DDGS() as ddgs:
            ddg_results = list(ddgs.images(query, max_results=5))
            for r in ddg_results:
                if r.get('image') and r['image'] not in urls:
                    urls.append(r['image'])
    except Exception as e:
        print("DDG image search error:", e)
        
    # 3. Unsplash high-quality placeholders if nothing else works
    if not urls:
        urls.append("https://images.unsplash.com/photo-1579783900882-c0d3dad7b119?w=600&auto=format&fit=crop&q=60")
        urls.append("https://images.unsplash.com/photo-1506744038136-46273834b3fb?w=600&auto=format&fit=crop&q=60")
        
    return urls[:5]

tools = [web_search, search_images]
llm_with_tools = llm.bind_tools(tools)

# Define State Structure
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# Refactored chat_node to fetch memories and orchestrate tools
def chat_node(state: ChatState, config: RunnableConfig):
    messages = state['messages']
    
    # Resolve user namespace (username) from config
    username = str(config.get("configurable", {}).get("username", "default_user"))
    
    # Only retrieve memories when the last message is a new user message
    memories = []
    if messages and messages[-1].type in ("human", "user"):
        last_user_message = messages[-1].content
        memories = retrieve_memory(user_id=username, query=last_user_message)
        
    # Inject system instruction instructing model how to use tools and format answers
    instructions = [
        "You are a helpful AI assistant. You have tools to search the web ('web_search') and find images ('search_images').",
        "When the user asks for information that requires search, or requests images/photos, use the appropriate tools.",
        "When you present your final answer, format references and images clearly at the end of the text:",
        "- References must be listed under a '**References:**' header as clickable links, e.g. '[Title](URL)'.",
        "- Images must be listed under an '**Images:**' header using markdown image syntax, e.g. '![Title](URL)'."
    ]
    if memories:
        memory_strings = [m["content"] for m in memories]
        instructions.append("Relevant user memories to keep in mind:\n- " + "\n- ".join(memory_strings))
        
    system_instruction = SystemMessage(content="\n".join(instructions))
    
    # Run the model with instructions prepended
    response = llm_with_tools.invoke([system_instruction] + messages)
    return {"messages": [response]}

# Database Checkpointer
conn = sqlite3.connect(database='chatbot.db', check_same_thread=False)
checkpointer = SqliteSaver(conn=conn)

# State Graph Definition
graph = StateGraph(ChatState)
graph.add_node("chat_node", chat_node)
graph.add_node("tools", ToolNode(tools))

graph.add_edge(START, "chat_node")
graph.add_conditional_edges("chat_node", tools_condition)
graph.add_edge("tools", "chat_node")

chatbot = graph.compile(checkpointer=checkpointer)

# Helper function to list all thread_ids
def retrieve_all_threads():
    all_threads = set()
    for checkpoint in checkpointer.list(None):
        all_threads.add(checkpoint.config['configurable']['thread_id'])
    return list(all_threads)
