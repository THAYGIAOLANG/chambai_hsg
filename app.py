import streamlit as st

# ==========================================
# 1. CẤU HÌNH TRANG WEB & TÙY CHỈNH CSS
# ==========================================
st.set_page_config(
    page_title="AlgorEvaluator - Chẩn Đoán & Chấm Điểm Thuật Toán HSG",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

from db_firebase import TEACHER_PASSWORD, init_session_state
from ui_student import render_student_view
from ui_teacher import render_teacher_view

st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
        padding: 20px;
        border-radius: 12px;
        color: white;
        margin-bottom: 20px;
        box-shadow: 0 4px 15px rgba(0,0,0,0.1);
    }
    .main-header h1 { color: #ffffff !important; margin-bottom: 5px; font-weight: 700; font-size: 1.8rem; }
    .main-header p { color: #e0e6ed !important; margin: 0; font-size: 1rem; }

    .sample-box {
        background-color: #0f172a;
        color: #38bdf8;
        font-family: 'Courier New', Courier, monospace;
        padding: 12px;
        border-radius: 6px;
        font-size: 1rem;
        white-space: pre-wrap !important;
        word-break: break-word;
    }
    .file-badge {
        background-color: #e0f2fe;
        color: #0369a1;
        padding: 8px 14px;
        border-radius: 6px;
        font-weight: bold;
        display: inline-block;
        margin-bottom: 14px;
        border: 1px solid #bae6fd;
        font-size: 1rem;
    }
    .top-card {
        background: linear-gradient(135deg, #ffffff 0%, #f1f5f9 100%);
        border: 2px solid #cbd5e1;
        border-radius: 10px;
        padding: 15px;
        margin-bottom: 10px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.05);
    }
    .topic-card {
        background: linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%);
        border: 1.5px solid #93c5fd;
        border-left: 6px solid #1d4ed8;
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 12px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.04);
    }
    .topic-card h4 { margin: 0 0 6px 0; color: #1e3a8a; font-size: 1.15rem; }
    .topic-card p { margin: 0; color: #334155; font-size: 0.95rem; }
</style>
""", unsafe_allow_html=True)

# Khởi tạo dữ liệu Session State & đồng bộ Firebase
init_session_state()

# ==========================================
# 2. HEADER & SIDEBAR NAVIGATION
# ==========================================
st.markdown("""
<div class="main-header">
    <h1>⚡ AlgorEvaluator - Chẩn Đoán & Chấm Điểm Thuật Toán</h1>
    <p>Hệ thống Luyện Đề Thi & Chuyên Đề Chuyên Sâu Dành Cho Đội Tuyển HSG Tin Học — Thầy Hoàng</p>
</div>
""", unsafe_allow_html=True)

st.sidebar.image("https://cdn-icons-png.flaticon.com/512/2103/2103633.png", width=70)
st.sidebar.title("📌 Hệ Thống Xác Thực")

role_option = st.sidebar.radio("Bạn muốn truy cập vào:", ["👨‍🎓 Góc Học Sinh Luyện Đề", "👨‍🏫 Bàn Làm Việc Giáo Viên"])

st.sidebar.caption("⚡ Engine AI: **Gemini 2.5 Pro / Flash** (Tier 1 Active)")
st.sidebar.markdown("---")

if role_option == "👨‍🎓 Góc Học Sinh Luyện Đề":
    if st.session_state['user_role'] != 'student':
        st.sidebar.subheader("🔑 Đăng Nhập Học Sinh")
        st_user = st.sidebar.text_input("Tên đăng nhập:")
        st_pass = st.sidebar.text_input("Mật khẩu:", type="password")
        if st.sidebar.button("🔓 Đăng Nhập Học Sinh", type="primary"):
            accounts = st.session_state['student_accounts']
            if st_user in accounts and accounts[st_user] == st_pass:
                st.session_state['user_role'] = 'student'
                st.session_state['logged_student'] = st_user
                st.session_state['selected_student_topic'] = None
                st.sidebar.success(f"Xin chào {st_user}!")
                st.rerun()
            else:
                st.sidebar.error("❌ Mật khẩu hoặc tài khoản không chính xác!")
    else:
        st.sidebar.success(f"🟢 Tài khoản: **{st.session_state['logged_student']}**")
        if st.sidebar.button("🚪 Đăng Xuất"):
            st.session_state['user_role'] = None
            st.session_state['logged_student'] = None
            st.session_state['selected_student_topic'] = None
            st.rerun()
else:
    if st.session_state['user_role'] != 'teacher':
        st.sidebar.subheader("🔒 Đăng Nhập Giáo Viên")
        tc_pass = st.sidebar.text_input("Mật khẩu Quản trị:", type="password")
        if st.sidebar.button("🔑 Đăng Nhập Quản Trị", type="primary"):
            if tc_pass == TEACHER_PASSWORD:
                st.session_state['user_role'] = 'teacher'
                st.sidebar.success("Đăng nhập thành công!")
                st.rerun()
            else:
                st.sidebar.error("❌ Sai mật khẩu Quản trị!")
    else:
        st.sidebar.success("🟢 Quản trị viên: **Thầy Hoàng**")
        if st.sidebar.button("🚪 Đăng Xuất Quản Trị"):
            st.session_state['user_role'] = None
            st.rerun()

# ==========================================
# 3. ĐIỀU HƯỚNG GIAO DIỆN CHÍNH
# ==========================================
if role_option == "👨‍🎓 Góc Học Sinh Luyện Đề":
    render_student_view()
else:
    render_teacher_view()
