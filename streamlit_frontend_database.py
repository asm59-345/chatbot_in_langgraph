import streamlit as st
from langgraph_database_backend import chatbot, retrieve_all_threads
from langchain_core.messages import HumanMessage, AIMessage
import uuid
import threading
import re
from memory import render_memory_dashboard, extract_and_store, summarize_memory
from auth import register_user, authenticate_user, retrieve_user_threads, add_user_thread

# **************************************** UI Helper Functions *************************

def render_chat_message(role, content):
    """Render a chat message with structured layout for images and website references."""
    with st.chat_message(role):
        if role == 'user':
            st.markdown(content)
            return
            
        # Parse References and Images sections
        ref_match = re.search(r'\*\*References:\*\*(.*)', content, re.DOTALL | re.IGNORECASE)
        img_match = re.search(r'\*\*Images:\*\*(.*)', content, re.DOTALL | re.IGNORECASE)
        
        main_text = content
        references_text = ""
        images_text = ""
        
        if ref_match:
            references_text = ref_match.group(1).strip()
            main_text = main_text.replace(ref_match.group(0), "")
            
        if img_match:
            images_text = img_match.group(1).strip()
            main_text = main_text.replace(img_match.group(0), "")
            
        # Clean up any leftover markdown images in main text to avoid duplication
        main_text_cleaned = re.sub(r'!\[.*?\]\(.*?\)', '', main_text).strip()
        
        # Render main text
        st.markdown(main_text_cleaned)
        
        # Display Images Grid
        img_urls = re.findall(r'!\[(.*?)\]\((.*?)\)', images_text or content)
        if img_urls:
            st.markdown("#### 📷 Image Results")
            cols = st.columns(min(len(img_urls), 3))
            for idx, (title, url) in enumerate(img_urls):
                with cols[idx % 3]:
                    st.image(url, caption=title or f"Image {idx+1}", use_column_width=True)
                    
        # Display References
        ref_links = re.findall(r'\[(.*?)\]\((.*?)\)', references_text or content)
        ref_links = [(title, url) for title, url in ref_links if not url.startswith('!') and url not in [img[1] for img in img_urls]]
        
        if ref_links:
            with st.expander("🔗 Website References", expanded=True):
                for title, url in ref_links:
                    st.markdown(f"- [{title}]({url})")

def generate_thread_id():
    return uuid.uuid4()

def load_conversation(thread_id):
    state = chatbot.get_state(config={'configurable': {'thread_id': str(thread_id)}})
    return state.values.get('messages', [])


# **************************************** Authentication Layer ******************************

if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False

if 'username' not in st.session_state:
    st.session_state['username'] = None

if not st.session_state['logged_in']:
    # Show centered modern auth forms
    st.markdown("<h2 style='text-align: center;'>🧠 LangGraph Chatbot with Memory</h2>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: gray;'>Secure user login and persistent long-term memory profiles</p>", unsafe_allow_html=True)
    st.write("")
    
    tab_login, tab_signup = st.tabs(["🔑 Log In", "📝 Sign Up"])
    
    with tab_login:
        with st.form("login_form", clear_on_submit=False):
            username_input = st.text_input("Username").strip()
            password_input = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log In", use_container_width=True)
            if submitted:
                if not username_input or not password_input:
                    st.error("Please fill in all fields.")
                elif authenticate_user(username_input, password_input):
                    st.session_state['logged_in'] = True
                    st.session_state['username'] = username_input.lower()
                    st.success("Successfully logged in!")
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
                    
    with tab_signup:
        with st.form("signup_form", clear_on_submit=True):
            new_username = st.text_input("Choose Username").strip()
            new_password = st.text_input("Choose Password", type="password")
            confirm_password = st.text_input("Confirm Password", type="password")
            submitted = st.form_submit_button("Sign Up", use_container_width=True)
            if submitted:
                if not new_username or not new_password:
                    st.error("Fields cannot be empty.")
                elif len(new_password) < 6:
                    st.error("Password must be at least 6 characters long.")
                elif new_password != confirm_password:
                    st.error("Passwords do not match.")
                else:
                    if register_user(new_username, new_password):
                        st.success("Registration successful! You can now log in.")
                    else:
                        st.error("Username already exists or contains invalid characters.")

else:
    # **************************************** Authenticated Session Setup ******************************
    username = st.session_state['username']
    
    # Load user's conversations
    user_threads = retrieve_user_threads(username)
    
    # Select active thread_id
    if 'thread_id' not in st.session_state or str(st.session_state['thread_id']) not in user_threads:
        if user_threads:
            st.session_state['thread_id'] = uuid.UUID(user_threads[-1])
        else:
            new_tid = generate_thread_id()
            st.session_state['thread_id'] = new_tid
            add_user_thread(username, str(new_tid))
            user_threads.append(str(new_tid))
            
    # Load conversation history for the selected thread
    if 'message_history' not in st.session_state or not st.session_state['message_history']:
        messages = load_conversation(st.session_state['thread_id'])
        temp_messages = []
        for msg in messages:
            if isinstance(msg, HumanMessage):
                role = 'user'
            else:
                role = 'assistant'
            temp_messages.append({'role': role, 'content': msg.content})
        st.session_state['message_history'] = temp_messages


    # **************************************** Sidebar UI *********************************
    
    st.sidebar.title('LangGraph Chatbot')
    st.sidebar.write(f"Logged in as: **{username.capitalize()}**")
    
    if st.sidebar.button('Log Out', use_container_width=True):
        st.session_state['logged_in'] = False
        st.session_state['username'] = None
        st.session_state['thread_id'] = None
        st.session_state['message_history'] = []
        st.rerun()
        
    st.sidebar.markdown("---")
    
    if st.sidebar.button('New Chat', use_container_width=True):
        new_tid = generate_thread_id()
        st.session_state['thread_id'] = new_tid
        add_user_thread(username, str(new_tid))
        st.session_state['message_history'] = []
        st.rerun()
        
    st.sidebar.header('My Conversations')
    
    # Re-fetch user threads in reverse order (latest first)
    user_threads = retrieve_user_threads(username)
    for tid_str in user_threads[::-1]:
        is_current = (str(st.session_state['thread_id']) == tid_str)
        btn_label = f"💬 {tid_str[:8]}..." + (" (Active)" if is_current else "")
        if st.sidebar.button(btn_label, key=f"thread_{tid_str}", use_container_width=True):
            st.session_state['thread_id'] = uuid.UUID(tid_str)
            messages = load_conversation(tid_str)
            
            temp_messages = []
            for msg in messages:
                if isinstance(msg, HumanMessage):
                    role = 'user'
                else:
                    role = 'assistant'
                temp_messages.append({'role': role, 'content': msg.content})
                
            st.session_state['message_history'] = temp_messages
            st.rerun()


    # **************************************** Main UI ************************************
    
    tab_chat, tab_memory = st.tabs(["💬 Chat", "🧠 Memory Dashboard"])
    
    with tab_chat:
        # Render historical conversation turns using rich parser
        for message in st.session_state['message_history']:
            render_chat_message(message['role'], message['content'])
            
    user_input = st.chat_input('Type here')
    
    if user_input:
        # Append and render the user message
        st.session_state['message_history'].append({'role': 'user', 'content': user_input})
        with tab_chat:
            render_chat_message('user', user_input)
            
        CONFIG = {
            "configurable": {
                "thread_id": str(st.session_state["thread_id"]),
                "username": username
            },
            "metadata": {
                "thread_id": str(st.session_state["thread_id"]),
                "username": username
            },
            "run_name": "chat_turn",
        }
        
        # Generate and stream the assistant response
        with tab_chat:
            with st.chat_message('assistant'):
                # Filter stream to only yield final response chunks (skips intermediate tool calls)
                full_response = []
                def filtered_stream():
                    try:
                        for message_chunk, metadata in chatbot.stream(
                            {'messages': [HumanMessage(content=user_input)]},
                            config=CONFIG,
                            stream_mode='messages'
                        ):
                            if metadata.get("langgraph_node") == "chat_node":
                                if hasattr(message_chunk, "tool_call_chunks") and message_chunk.tool_call_chunks:
                                    continue
                                if hasattr(message_chunk, "tool_calls") and message_chunk.tool_calls:
                                    continue
                                if message_chunk.content:
                                    full_response.append(message_chunk.content)
                                    yield message_chunk.content
                    except Exception as e:
                        err_msg = str(e)
                        if "429" in err_msg or "quota" in err_msg.lower() or "limit" in err_msg.lower():
                            msg = "\n\n⚠️ **Gemini API rate limit/quota exceeded (429).** Please wait a few seconds and try again."
                        else:
                            msg = f"\n\n⚠️ **API Error:** {err_msg}"
                        full_response.append(msg)
                        yield msg
                                
                st.write_stream(filtered_stream())
                ai_message = "".join(full_response)
                
                # Post-process and render the references and images immediately for the streamed response
                ref_match = re.search(r'\*\*References:\*\*(.*)', ai_message, re.DOTALL | re.IGNORECASE)
                img_match = re.search(r'\*\*Images:\*\*(.*)', ai_message, re.DOTALL | re.IGNORECASE)
                
                img_urls = re.findall(r'!\[(.*?)\]\((.*?)\)', (img_match.group(1) if img_match else "") or ai_message)
                ref_links = re.findall(r'\[(.*?)\]\((.*?)\)', (ref_match.group(1) if ref_match else "") or ai_message)
                ref_links = [(title, url) for title, url in ref_links if not url.startswith('!') and url not in [img[1] for img in img_urls]]
                
                if img_urls:
                    st.markdown("#### 📷 Image Results")
                    cols = st.columns(min(len(img_urls), 3))
                    for idx, (title, url) in enumerate(img_urls):
                        with cols[idx % 3]:
                            st.image(url, caption=title or f"Image {idx+1}", use_column_width=True)
                            
                if ref_links:
                    with st.expander("🔗 Website References", expanded=True):
                        for title, url in ref_links:
                            st.markdown(f"- [{title}]({url})")
                            
        st.session_state['message_history'].append({'role': 'assistant', 'content': ai_message})
        
        # Trigger background thread for memory processing (scoped to username)
        recent_msgs = [
            HumanMessage(content=user_input),
            AIMessage(content=ai_message)
        ]
        threading.Thread(
            target=lambda: [
                extract_and_store(user_id=username, messages=recent_msgs),
                summarize_memory(user_id=username, messages=recent_msgs)
            ]
        ).start()
        
    # Render memory dashboard in the tab (scoped to username)
    with tab_memory:
        render_memory_dashboard(username)