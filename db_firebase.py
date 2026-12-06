import os
import re
import requests
import unicodedata
import streamlit as st

# ==========================================
# CẤU HÌNH BẢO MẬT & HẰNG SỐ HỆ THỐNG
# ==========================================
raw_api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", ""))
GEMINI_API_KEY = "".join(c for c in raw_api_key if ord(c) < 128).strip()

TEACHER_PASSWORD = st.secrets.get("TEACHER_PASSWORD", "hoang123")
FIREBASE_URL = st.secrets.get("FIREBASE_URL", "").rstrip("/")

DEFAULT_TOPIC_NAME = "📚 Bài tập Luyện tập Chung"

DEFAULT_PROBLEMS = [
    {
        "id": 0,
        "ten_bai": "TỔNG DÃY CON CỰC ĐẠI (MAXSUB)",
        "chu_de": "📚 Chuyên đề 1: Quy hoạch động & Mảng cộng dồn",
        "loai_goi": "📚 Chuyên đề",
        "io_mode": "Đọc/Ghi Tệp (.INP / .OUT)",
        "file_inp": "MAXSUB.INP",
        "file_out": "MAXSUB.OUT",
        "is_visible": True,
        "de_bai": "Cho mảng $A$ gồm $N$ số nguyên. Hãy tìm dãy con liên tục có tổng lớn nhất.\n\n**Giới hạn:**\n* $N \\le 10^5$\n* $\\vert{}A_i\\vert{} \\le 10^9$",
        "sample_in_1": "5\n2 -3 4 -1 2",
        "sample_out_1": "5",
        "gen_code": """# Mã Python sinh bộ 5 test: Test 1 (mẫu), Test 2 (biên N=1), Test 3 (toàn âm), Test 4 (N=10^4), Test 5 (N=10^5)
import random

def generate_test(test_id):
    if test_id == 1:
        return "5\\n2 -3 4 -1 2"
    elif test_id == 2:
        return "1\\n-1000000000"
    elif test_id == 3:
        n = 1000
        arr = [random.randint(-10**9, -1) for _ in range(n)]
        return f"{n}\\n" + " ".join(map(str, arr))
    elif test_id == 4:
        n = 10000
        arr = [random.randint(-10**9, 10**9) for _ in range(n)]
        return f"{n}\\n" + " ".join(map(str, arr))
    else:
        n = 100000
        arr = [random.randint(-10**9, 10**9) for _ in range(n)]
        return f"{n}\\n" + " ".join(map(str, arr))
""",
        "code_mau": """#include <iostream>
using namespace std;
int main() {
    freopen("MAXSUB.INP", "r", stdin);
    freopen("MAXSUB.OUT", "w", stdout);
    ios_base::sync_with_stdio(false); cin.tie(NULL);
    int n; if (!(cin >> n)) return 0;
    long long max_s = -1e18, cur = 0;
    for(int i = 0; i < n; i++) {
        long long x; cin >> x;
        cur = max(x, cur + x);
        max_s = max(max_s, cur);
    }
    cout << max_s;
    return 0;
}"""
    }
]

DEFAULT_ACCOUNTS = {
    "hocsinh01": "123456",
    "hocsinh02": "123456"
}

# ==========================================
# HÀM TIỆN ÍCH CHUẨN HÓA VĂN BẢN & DỮ LIỆU
# ==========================================
def sanitize_text(text):
    if not isinstance(text, str):
        text = str(text)
    text = unicodedata.normalize('NFC', text)
    return text.encode('utf-8', 'ignore').decode('utf-8')

def sanitize_filename(name):
    """Chuẩn hóa tên file an toàn khi tải xuống .cpp hoặc .zip"""
    clean = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode('ascii')
    clean = re.sub(r'[^\w\s-]', '', clean).strip()
    clean = re.sub(r'[-\s]+', '_', clean)
    return clean if clean else "solution"

def normalize_output(text):
    if not text:
        return ""
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join([l for l in lines if l != ""]).strip()

def get_prob_topic(prob):
    if not isinstance(prob, dict):
        return DEFAULT_TOPIC_NAME
    t = prob.get("chu_de", "").strip()
    return t if t else DEFAULT_TOPIC_NAME

def get_prob_type(prob):
    if not isinstance(prob, dict):
        return "📚 Chuyên đề"
    return prob.get("loai_goi", "📚 Chuyên đề")

def group_problems_by_topic(prob_list):
    """Gom nhóm danh sách bài tập theo Chủ đề / Đề thi"""
    grouped = {}
    for idx, p in enumerate(prob_list):
        if not isinstance(p, dict):
            continue
        topic = get_prob_topic(p)
        if topic not in grouped:
            grouped[topic] = {
                "loai_goi": get_prob_type(p),
                "items": []
            }
        grouped[topic]["items"].append((idx, p))
    return grouped

# ==========================================
# ĐỒNG BỘ DỮ LIỆU FIREBASE & XẾP HẠNG KỶ LỤC
# ==========================================
def normalize_firebase_list(raw_data, default_val):
    """Chuẩn hóa dữ liệu từ Firebase tránh lỗi lệch kiểu dict/None"""
    if raw_data is None:
        return default_val
    if isinstance(raw_data, list):
        return [item for item in raw_data if isinstance(item, dict)]
    if isinstance(raw_data, dict):
        return [v for _, v in sorted(raw_data.items(), key=lambda x: str(x[0])) if isinstance(v, dict)]
    return default_val

def db_get(endpoint, default_value):
    if not FIREBASE_URL:
        return default_value
    try:
        url = f"{FIREBASE_URL}/{endpoint}.json"
        res = requests.get(url, timeout=6)
        if res.status_code == 200 and res.json() is not None:
            data = res.json()
            if endpoint == "problems":
                return normalize_firebase_list(data, default_value)
            return data
    except Exception:
        pass
    return default_value

def db_save(endpoint, data):
    if not FIREBASE_URL:
        return
    try:
        url = f"{FIREBASE_URL}/{endpoint}.json"
        requests.put(url, json=data, timeout=6)
    except Exception as e:
        st.error(f"Lỗi đồng bộ Firebase: {e}")

def get_best_submission_for_problem(sub_list, prob_title):
    """Lấy đúng bản ghi kỷ lục tốt nhất (Điểm cao nhất -> Thời gian chạy thấp nhất) cho 1 bài"""
    if not isinstance(sub_list, list):
        return None
    target = prob_title.strip().upper()
    matching = [s for s in sub_list if isinstance(s, dict) and s.get('ten_bai', '').strip().upper() == target]
    if not matching:
        return None
    matching.sort(key=lambda x: (-float(x.get('diem', 0.0)), float(x.get('exec_ms', 999999.0))))
    return matching[0]

def get_deduplicated_best_submissions(sub_list):
    """Trả về danh sách kỷ lục tốt nhất (mỗi bài 1 bản ghi tối ưu nhất)"""
    if not isinstance(sub_list, list):
        return []
    best_map = {}
    for s in sub_list:
        if not isinstance(s, dict):
            continue
        key = s.get('ten_bai', '').strip().upper()
        if not key:
            continue
        if key not in best_map:
            best_map[key] = s
        else:
            cur_best = best_map[key]
            sc_new, ms_new = float(s.get('diem', 0.0)), float(s.get('exec_ms', 999999.0))
            sc_old, ms_old = float(cur_best.get('diem', 0.0)), float(cur_best.get('exec_ms', 999999.0))
            if (sc_new > sc_old) or (sc_new == sc_old and ms_new < ms_old):
                best_map[key] = s
    return list(best_map.values())

def get_top_students(top_n=3):
    all_subs = db_get("submissions", st.session_state['submissions_db'])
    if not isinstance(all_subs, dict):
        all_subs = {}
    all_st_accounts = list(st.session_state.get('student_accounts', {}).keys())

    leaderboard = []
    for st_id in all_st_accounts:
        best_subs = get_deduplicated_best_submissions(all_subs.get(st_id, []))
        if len(best_subs) > 0:
            total_score = sum(float(s.get('diem', 0.0)) for s in best_subs)
            ac_count = sum(1 for s in best_subs if float(s.get('diem', 0.0)) == 10.0)
            avg_score = total_score / len(best_subs)
            leaderboard.append({
                "st_id": st_id,
                "ac_count": ac_count,
                "total_score": total_score,
                "avg_score": avg_score
            })

    leaderboard.sort(key=lambda x: (x["ac_count"], x["total_score"], x["avg_score"]), reverse=True)
    return leaderboard[:top_n]

def init_session_state():
    """Khởi tạo toàn bộ Session State mặc định từ Firebase"""
    if 'problems_db' not in st.session_state:
        st.session_state['problems_db'] = db_get("problems", DEFAULT_PROBLEMS)
    if 'student_accounts' not in st.session_state:
        st.session_state['student_accounts'] = db_get("accounts", DEFAULT_ACCOUNTS)
    if 'submissions_db' not in st.session_state:
        st.session_state['submissions_db'] = db_get("submissions", {})
    if 'top_display_count' not in st.session_state:
        st.session_state['top_display_count'] = db_get("top_count", 3)

    defaults = {
        'user_role': None,
        'logged_student': None,
        'active_teacher_tab': 0,
        'selected_student_topic': None,
        'current_student_problem_idx': 0,
        'last_grade_result': None,
        'selected_problem_id': -1,
        'batch_parsed_problems': []
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
