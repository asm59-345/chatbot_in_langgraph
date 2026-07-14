from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated
# OLD (commented)
# from langchain_core.messages import BaseMessage
# NEW: Import SystemMessage and RunnableConfig for memory injection
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from memory import retrieve_memory
from langchain_google_genai import ChatGoogleGenerativeAI # NEW: Restored import
from langgraph.checkpoint.memory import InMemorySaver # NEW: Restored import
from langgraph.graph.message import add_messages # NEW: Restored import
from dotenv import load_dotenv # NEW: Restored import

# NEW: load env variables and initialize LLM
load_dotenv()
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash")

# OLD (commented)
# class ChatState(TypedDict):
#     messages: Annotated[list[BaseMessage], add_messages]
# 
# def chat_node(state: ChatState):
#     messages = state['messages']
#     response = llm.invoke(messages)
#     return {"messages": [response]}

# NEW: Define ChatState state structure
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# NEW: Refactored chat_node to fetch and prepend long-term memories conditionally
def chat_node(state: ChatState, config: RunnableConfig):
    messages = state['messages']
    
    # Resolve user namespace (thread_id) from config
    thread_id = str(config.get("configurable", {}).get("thread_id", "default_user"))
    
    # Extract last user query text
    last_user_message = ""
    for msg in reversed(messages):
        if msg.type in ("human", "user"):
            last_user_message = msg.content
            break
            
    # Conditional retrieve: only fetch memories if keyword router detects user context intent
    memories = []
    if last_user_message:
        memories = retrieve_memory(user_id=thread_id, query=last_user_message)
        
    # Inject memories in LLM input stream
    if memories:
        memory_strings = [m["content"] for m in memories]
        system_instruction = "Relevant user memories to keep in mind:\n- " + "\n- ".join(memory_strings)
        messages = [SystemMessage(content=system_instruction)] + messages
        
    response = llm.invoke(messages)
    return {"messages": [response]}

# Checkpointer
checkpointer = InMemorySaver()

graph = StateGraph(ChatState)
graph.add_node("chat_node", chat_node)
graph.add_edge(START, "chat_node")
graph.add_edge("chat_node", END)

chatbot = graph.compile(checkpointer=checkpointer)