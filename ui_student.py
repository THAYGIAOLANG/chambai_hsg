import time
import streamlit as st
from db_firebase import (
    GEMINI_API_KEY,
    DEFAULT_TOPIC_NAME,
    sanitize_text,
    sanitize_filename,
    normalize_output,
    group_problems_by_topic,
    db_get,
    db_save,
    get_best_submission_for_problem,
    get_deduplicated_best_submissions,
    get_top_students,
)
from judge_engine import (
    extract_freopen_files,
    cleanup_temp_files,
    compile_cpp,
    run_testcase_smart,
    execute_generator_script,
)
from ai_service import generate_student_feedback

def clear_code_callback(ed_key, trk_key):
    """Callback xóa sạch khung code trước khi widget khởi tạo lại"""
    st.session_state[ed_key] = ""
    st.session_state[trk_key] = None

def render_student_view():
    visible_problems = [p for p in st.session_state['problems_db'] if isinstance(p, dict) and p.get('is_visible', True) == True]
    grouped_visible = group_problems_by_topic(visible_problems)

    if st.session_state['user_role'] != 'student':
        st.warning("🔒 **YÊU CẦU ĐĂNG NHẬP:** Vui lòng đăng nhập tài khoản Học sinh ở thanh Menu bên trái để vào phòng luyện Đề thi & Chuyên đề!")

        top_limit = st.session_state.get('top_display_count', 3)
        top_students = get_top_students(top_limit)

        if len(top_students) > 0:
            st.markdown(f"## 🏆 Bảng Vinh Danh Top {len(top_students)} Học Sinh Tích Cực Nhất")
            cols = st.columns(len(top_students))
            medals = ["🥇 QUÁN QUÂN", "🥈 Á QUÂN", "🥉 HẠNG 3", "🏅 TOP HỌC SINH"]

            for i, st_info in enumerate(top_students):
                with cols[i]:
                    st.markdown(f"""
                    <div class="top-card">
                        <h4>{medals[min(i, 3)]}: <span style="color:#0284c7;">{st_info['st_id']}</span></h4>
                        <p>✅ Bài đạt 10/10 (AC): <b>{st_info['ac_count']} Bài</b></p>
                        <p>🎯 Tổng điểm tích lũy: <b>{st_info['total_score']:.1f} điểm</b></p>
                        <p>⭐ Điểm trung bình: <b>{st_info['avg_score']:.1f} / 10 điểm</b></p>
                    </div>
                    """, unsafe_allow_html=True)
            st.markdown("---")

        st.markdown("## 📂 Danh Sách Đề Thi & Chuyên Đề Đang Mở")
        if len(grouped_visible) == 0:
            st.info("Hiện tại chưa có Đề thi hoặc Chuyên đề nào được công khai.")
        else:
            for topic_name, info in grouped_visible.items():
                prob_count = len(info["items"])
                badge_type = info["loai_goi"]
                prob_names_preview = ", ".join([p['ten_bai'] for _, p in info["items"]])
                st.markdown(f"""
                <div class="topic-card">
                    <h4>{topic_name} <span style="font-size:0.85rem; background:#dbeafe; color:#1e40af; padding:3px 10px; border-radius:12px; margin-left:8px;">{badge_type} • {prob_count} bài</span></h4>
                    <p><b>Danh sách bài:</b> {prob_names_preview}</p>
                </div>
                """, unsafe_allow_html=True)
            st.caption("🔒 *Hãy đăng nhập tài khoản Học sinh ở cột bên trái để chọn Chủ đề / Đề thi và gửi mã nguồn C++!*")

    elif len(grouped_visible) == 0:
        st.info("📚 Hiện tại chưa có Đề thi hoặc Chuyên đề nào được công khai.")
    else:
        student_id = st.session_state['logged_student']
        user_subs = get_deduplicated_best_submissions(st.session_state['submissions_db'].get(student_id, []))
        best_scores_map = {s.get('ten_bai', '').strip().upper(): float(s.get('diem', 0.0)) for s in user_subs}

        student_tab1, student_tab2 = st.tabs(["📂 Luyện Theo Đề Thi / Chủ Đề", "📊 Thống Kê Điểm Số & Kho Code Kỷ Lục"])

        with student_tab1:
            curr_topic = st.session_state.get('selected_student_topic')

            if not curr_topic or curr_topic not in grouped_visible:
                st.subheader("📂 Chọn Đề Thi Hoặc Chuyên Đề Luyện Tập")
                st.caption("Bấm vào một **Đề thi** hoặc **Chuyên đề** bên dưới để mở danh sách các bài tập bên trong:")

                topic_keys = list(grouped_visible.keys())
                for t_idx, t_name in enumerate(topic_keys):
                    t_info = grouped_visible[t_name]
                    t_probs = [p for _, p in t_info["items"]]
                    total_p = len(t_probs)

                    ac_p = 0
                    sum_sc = 0.0
                    for p in t_probs:
                        sc = best_scores_map.get(p['ten_bai'].strip().upper(), -1.0)
                        if sc >= 0:
                            sum_sc += sc
                            if sc == 10.0:
                                ac_p += 1

                    c_card, c_btn = st.columns([4, 1.2])
                    with c_card:
                        st.markdown(f"""
                        <div class="topic-card">
                            <h4>{t_name} <span style="font-size:0.82rem; background:#dbeafe; color:#1e40af; padding:2px 9px; border-radius:10px; margin-left:6px;">{t_info['loai_goi']}</span></h4>
                            <p>📌 Số lượng: <b>{total_p} bài</b> &nbsp;|&nbsp; ✅ Hoàn thành tối đa (10đ): <b>{ac_p}/{total_p} bài</b> &nbsp;|&nbsp; 🎯 Điểm gói này: <b>{sum_sc:.1f}/{total_p*10:.0f}</b></p>
                        </div>
                        """, unsafe_allow_html=True)
                    with c_btn:
                        st.write("")
                        st.write("")
                        if st.button("🚀 VÀO LÀM BÀI", key=f"enter_topic_{t_idx}", type="primary", width="stretch"):
                            st.session_state['selected_student_topic'] = t_name
                            st.session_state['current_student_problem_idx'] = 0
                            st.session_state['last_grade_result'] = None
                            st.rerun()
            else:
                col_back, col_topic_title = st.columns([1.3, 3.7])
                with col_back:
                    if st.button("⬅️ CHỌN CHỦ ĐỀ KHÁC", type="secondary", width="stretch"):
                        st.session_state['selected_student_topic'] = None
                        st.session_state['last_grade_result'] = None
                        st.rerun()
                with col_topic_title:
                    st.markdown(f"### 📂 {curr_topic}")

                topic_probs = [p for _, p in grouped_visible[curr_topic]["items"]]

                prob_labels = []
                for idx_p, p in enumerate(topic_probs):
                    sc = best_scores_map.get(p['ten_bai'].strip().upper(), -1.0)
                    if sc == 10.0:
                        status_tag = "✅ [10.0đ - AC]"
                    elif sc >= 0:
                        status_tag = f"🟡 [{sc:.1f}đ]"
                    else:
                        status_tag = "⚪ [Chưa làm]"
                    prob_labels.append(f"Bài {idx_p+1}: {p['ten_bai']}  —  {status_tag}")

                curr_p_idx = st.session_state.get('current_student_problem_idx', 0)
                if curr_p_idx >= len(topic_probs):
                    curr_p_idx = 0
                    st.session_state['current_student_problem_idx'] = 0

                chosen_label = st.radio(
                    "🎯 Chọn bài tập trong chủ đề này để xem đề và nộp code:",
                    prob_labels,
                    index=curr_p_idx,
                    key=f"radio_prob_in_{curr_topic}"
                )
                new_p_idx = prob_labels.index(chosen_label)
                if new_p_idx != curr_p_idx:
                    st.session_state['current_student_problem_idx'] = new_p_idx
                    st.session_state['last_grade_result'] = None
                    st.rerun()

                prob = topic_probs[st.session_state['current_student_problem_idx']]

                st.markdown("---")
                st.subheader(f"📝 {prob['ten_bai']}")

                if prob['io_mode'] == "Đọc/Ghi Tệp (.INP / .OUT)":
                    st.markdown(f'<div class="file-badge">📁 Hình thức nạp dữ liệu: Đọc từ tệp <code>{prob["file_inp"]}</code> — Ghi ra tệp <code>{prob["file_out"]}</code></div>', unsafe_allow_html=True)
                else:
                    st.markdown('<div class="file-badge">⌨️ Hình thức nạp dữ liệu: Nhập từ bàn phím (cin) — In ra màn hình (cout)</div>', unsafe_allow_html=True)

                with st.container():
                    st.markdown(prob["de_bai"])
                    st.markdown("### 🧪 Ví dụ Minh Họa Đề Bài:")
                    col1, col2 = st.columns(2)
                    col1.caption("📥 **Input Mẫu:**"); col1.markdown(f'<div class="sample-box">{prob.get("sample_in_1", "")}</div>', unsafe_allow_html=True)
                    col2.caption("📤 **Output Mẫu:**"); col2.markdown(f'<div class="sample-box">{prob.get("sample_out_1", "")}</div>', unsafe_allow_html=True)

                existing_best_sub = get_best_submission_for_problem(user_subs, prob['ten_bai'])
                if existing_best_sub and existing_best_sub.get('code_cpp', '').strip():
                    with st.expander(f"🏆 Xem lại Code C++ Kỷ Lục Tốt Nhất của em trên bài này ({existing_best_sub.get('diem', 0.0):.1f}/10đ — {existing_best_sub.get('thoi_gian_chay', '')})", expanded=False):
                        st.code(existing_best_sub.get('code_cpp', ''), language='cpp')

                st.markdown("---")
                st.subheader("💻 Nộp Mã Nguồn Bài Giải (C++)")

                prob_unique_key = f"{curr_topic}_{prob['ten_bai']}"
                editor_widget_key = f"txt_area_widget_{prob_unique_key}"
                if editor_widget_key not in st.session_state:
                    st.session_state[editor_widget_key] = ""

                file_tracker_key = f"last_uploaded_file_{prob_unique_key}"
                if file_tracker_key not in st.session_state:
                    st.session_state[file_tracker_key] = None

                col_up, col_edit = st.columns([1, 2])

                uploaded_code_direct = ""
                with col_up:
                    st.markdown("**Cách 1: Tải tệp mã nguồn (.cpp):**")
                    cpp_file = st.file_uploader("Chọn file .cpp từ máy tính:", type=["cpp", "c", "txt"], key=f"uploader_{prob_unique_key}")
                    if cpp_file is not None:
                        raw_bytes = cpp_file.getvalue()
                        try:
                            file_code_str = raw_bytes.decode('utf-8-sig')
                        except UnicodeDecodeError:
                            file_code_str = raw_bytes.decode('latin-1', errors='ignore')
                        uploaded_code_direct = sanitize_text(file_code_str)

                        if st.session_state[file_tracker_key] != cpp_file.name:
                            st.session_state[file_tracker_key] = cpp_file.name
                            st.session_state[editor_widget_key] = uploaded_code_direct
                            st.rerun()

                with col_edit:
                    st.markdown("**Cách 2: Gõ/Dán code C++ trực tiếp:**")
                    pasted_code = st.text_area("Khung chỉnh sửa mã nguồn:", height=260, placeholder="// Nhập hoặc dán mã nguồn C++ của em vào đây...", key=editor_widget_key)

                    st.button(
                        "🗑️ XOÁ SẠCH KHUNG CODE",
                        type="secondary",
                        on_click=clear_code_callback,
                        args=(editor_widget_key, file_tracker_key),
                        key=f"clear_btn_{prob_unique_key}"
                    )

                final_code_to_grade = pasted_code.strip() if pasted_code.strip() else uploaded_code_direct.strip()
                btn_submit = st.button("🚀 CHẤM BÀI & PHÂN TÍCH THUẬT TOÁN", type="primary", width="stretch")

                if btn_submit:
                    if not final_code_to_grade:
                        st.error("⚠️ Khung mã nguồn đang trống! Em hãy dán code C++ hoặc tải file lên trước khi bấm Chấm bài.")
                    elif not GEMINI_API_KEY:
                        st.error("⚠️ Hệ thống chưa cấu hình `GEMINI_API_KEY`!")
                    else:
                        f_in_cfg = prob.get("file_inp", "BAILAM.INP").strip()
                        f_out_cfg = prob.get("file_out", "BAILAM.OUT").strip()
                        gen_script = prob.get("gen_code", "")
                        teacher_code_str = prob.get("code_mau", "")

                        t_in_set, t_out_set = extract_freopen_files(teacher_code_str)
                        s_in_set, s_out_set = extract_freopen_files(final_code_to_grade)

                        all_inp_candidates = {f_in_cfg} | t_in_set | s_in_set
                        all_out_candidates = {f_out_cfg} | t_out_set | s_out_set

                        temp_files_to_clean = list(
                            {"teacher.cpp", "student.cpp", "teacher.exec", "student.exec", "teacher.exec.exe", "student.exec.exe"}
                            | all_inp_candidates
                            | all_out_candidates
                        )

                        with st.spinner("⏳ Đang biên dịch code mẫu, sinh bộ 5 testcase và phân tích thuật toán chuyên sâu..."):
                            try:
                                with open("teacher.cpp", "w", encoding="utf-8") as f:
                                    f.write(teacher_code_str)
                                t_compile_ok, t_err = compile_cpp("teacher.cpp", "teacher.exec")

                                with open("student.cpp", "w", encoding="utf-8") as f:
                                    f.write(final_code_to_grade)
                                s_compile_ok, s_compile_err = compile_cpp("student.cpp", "student.exec")

                                if not t_compile_ok:
                                    st.error("❌ **LỖI HỆ THỐNG:** Code mẫu của Giáo viên chưa biên dịch được!")
                                    st.code(t_err, language="bash")
                                elif not s_compile_ok:
                                    st.error("❌ **LỖI BIÊN DỊCH (Compile Error):**")
                                    st.code(s_compile_err, language="bash")
                                else:
                                    passed_tests = 0
                                    total_exec_time = 0.0
                                    test_results_detail = []

                                    for t_idx in range(1, 6):
                                        test_inp = execute_generator_script(gen_script, t_idx)
                                        if not test_inp:
                                            test_inp = prob.get("sample_in_1", "")

                                        t_status, correct_out, _ = run_testcase_smart("teacher.exec", test_inp, all_inp_candidates, all_out_candidates, time_limit=2.0)
                                        status, student_out, exec_t = run_testcase_smart("student.exec", test_inp, all_inp_candidates, all_out_candidates, time_limit=1.0)
                                        total_exec_time += exec_t

                                        norm_st = normalize_output(student_out)
                                        norm_tc = normalize_output(correct_out)

                                        is_correct = (status == "OK" and t_status == "OK" and norm_tc != "" and norm_st == norm_tc)
                                        if is_correct:
                                            passed_tests += 1
                                            test_results_detail.append({
                                                "Test": f"Test {t_idx}",
                                                "Trạng thái": "🟢 Đúng (AC)",
                                                "Thời gian": f"{exec_t:.1f} ms",
                                                "Ghi chú đối chiếu": "Khớp đáp án chuẩn"
                                            })
                                        else:
                                            if t_status != "OK" or norm_tc == "":
                                                fail_type = "⚠️ Lỗi sinh đáp án chuẩn"
                                                note_msg = "Code mẫu của đề chưa xuất kết quả"
                                            elif status != "OK":
                                                fail_type = f"🔴 Lỗi chạy ({status})"
                                                note_msg = "Vượt thời gian hoặc lỗi bộ nhớ"
                                            else:
                                                fail_type = "🔴 Sai kết quả (WA)"
                                                st_prev = (norm_st[:40] + "...") if len(norm_st) > 40 else (norm_st if norm_st else "<Rỗng>")
                                                tc_prev = (norm_tc[:40] + "...") if len(norm_tc) > 40 else norm_tc
                                                note_msg = f"Bài làm xuất: [{st_prev}] | Chuẩn: [{tc_prev}]"
                                            test_results_detail.append({
                                                "Test": f"Test {t_idx}",
                                                "Trạng thái": fail_type,
                                                "Thời gian": f"{exec_t:.1f} ms",
                                                "Ghi chú đối chiếu": note_msg
                                            })

                                    calculated_score = float(passed_tests * 2.0)
                                    status_display = f"AC ({passed_tests}/5 Test)" if passed_tests == 5 else f"WA ({passed_tests}/5 Test)"

                                    feedback_text = generate_student_feedback(
                                        prob['de_bai'],
                                        passed_tests,
                                        calculated_score,
                                        test_results_detail,
                                        final_code_to_grade
                                    )

                                    latest_all_subs = db_get("submissions", st.session_state['submissions_db'])
                                    if not isinstance(latest_all_subs, dict):
                                        latest_all_subs = {}
                                    st.session_state['submissions_db'] = latest_all_subs

                                    if student_id not in st.session_state['submissions_db'] or not isinstance(st.session_state['submissions_db'][student_id], list):
                                        st.session_state['submissions_db'][student_id] = []

                                    sub_record = {
                                        "ten_bai": prob['ten_bai'],
                                        "chu_de": curr_topic,
                                        "diem": calculated_score,
                                        "trang_thai": status_display,
                                        "thoi_gian_chay": f"{total_exec_time:.2f} ms",
                                        "exec_ms": total_exec_time,
                                        "thoi_gian_nop": time.strftime("%H:%M:%S %d/%m/%Y"),
                                        "nhan_xet_ai": feedback_text,
                                        "test_details": test_results_detail,
                                        "code_cpp": final_code_to_grade
                                    }

                                    st_subs = get_deduplicated_best_submissions(st.session_state['submissions_db'][student_id])
                                    target_title = prob['ten_bai'].strip().upper()
                                    existing_idx = next((i for i, s in enumerate(st_subs) if s.get('ten_bai', '').strip().upper() == target_title), -1)

                                    if existing_idx == -1:
                                        st_subs.append(sub_record)
                                        st.toast("🎉 Đã lưu bài nộp & mã nguồn kỷ lục thành công!", icon="✅")
                                    else:
                                        old_rec = st_subs[existing_idx]
                                        old_score = float(old_rec.get('diem', 0.0))
                                        old_ms = float(old_rec.get('exec_ms', 999999.0))
                                        old_has_code = bool(old_rec.get('code_cpp', '').strip())

                                        if (calculated_score > old_score) or (calculated_score == old_score and total_exec_time < old_ms) or (calculated_score == old_score and not old_has_code):
                                            st_subs[existing_idx] = sub_record
                                            st.toast("🎉 Đã cập nhật kỷ lục bài làm & code tốt nhất của em!", icon="🏆")
                                        else:
                                            st.toast("ℹ️ Lần nộp này chưa vượt qua kỷ lục điểm/thời gian tốt nhất trước đó.", icon="📌")

                                    st.session_state['submissions_db'][student_id] = st_subs
                                    st.session_state['last_grade_result'] = sub_record
                                    db_save("submissions", st.session_state['submissions_db'])
                            finally:
                                cleanup_temp_files(temp_files_to_clean)

                if st.session_state['last_grade_result'] is not None:
                    res = st.session_state['last_grade_result']
                    st.markdown("---")
                    col_res_title, col_reset_btn = st.columns([3, 1])

                    with col_res_title:
                        st.subheader("📊 BÁO CÁO KẾT QUẢ CHẤM MÁY & PHÂN TÍCH THUẬT TOÁN")
                    with col_reset_btn:
                        if st.button("🔄 LÀM LẠI / CHẤM LẠI BÀI NÀY", type="secondary", width="stretch"):
                            st.session_state['last_grade_result'] = None
                            st.toast("Đã xóa báo cáo cũ. Em hãy sửa lại code và bấm CHẤM BÀI nhé!", icon="✨")
                            st.rerun()

                    m1, m2, m3 = st.columns(3)
                    is_perfect = (res['diem'] == 10.0)
                    m1.metric("Trạng Thái Bài Làm", res['trang_thai'], delta="🟢 Đạt điểm tối đa (AC)" if is_perfect else "🔴 Chưa đạt (WA)", delta_color="normal" if is_perfect else "inverse")
                    m2.metric("Thời Gian Chạy Tổng 5 Test", res['thoi_gian_chay'], delta="Tối ưu")
                    m3.metric("Điểm Số Đạt Được", f"{res['diem']:.1f}/10")

                    if "test_details" in res:
                        st.markdown("### 📋 Kết Quả Chi Tiết 5 Bộ Test Sinh Động:")
                        st.dataframe(res["test_details"], width="stretch")

                    st.markdown("### 💡 Chẩn Đoán & Gợi Ý Tối Ưu Từ Huấn Luyện Viên AI:")
                    st.markdown(res['nhan_xet_ai'])

        with student_tab2:
            st.subheader(f"📊 Bảng Thống Kê & Kho Code Kỷ Lục Của: {student_id}")
            if len(user_subs) == 0:
                st.info("💡 Em chưa nộp bài tập nào. Hãy sang Tab '📂 Luyện Theo Đề Thi / Chủ Đề' để thử sức nhé!")
            else:
                st.markdown("### 🏆 Bảng Tổng Hợp Kỷ Lục Tốt Nhất Trên Từng Bài:")
                best_data = [{
                    "Chủ Đề / Đề Thi": sub.get('chu_de', DEFAULT_TOPIC_NAME),
                    "Tên Bài Tập": sub['ten_bai'],
                    "Điểm Số Cao Nhất": f"{sub['diem']:.1f}/10",
                    "Thời Gian Chạy": sub['thoi_gian_chay'],
                    "Thời Gian Nộp Kỷ Lục": sub['thoi_gian_nop'],
                    "Trạng Thái": "🟢 Đạt điểm tối đa" if sub['diem'] == 10 else "🟡 Cần tối ưu thêm"
                } for sub in user_subs]
                st.dataframe(best_data, width="stretch")

                st.markdown("---")
                st.markdown("### 📜 Xem & Tải Mã Nguồn C++ Kỷ Lục Tốt Nhất:")
                for idx, sub in enumerate(user_subs):
                    with st.expander(f"📌 Bài {idx+1}: {sub['ten_bai']} — Điểm Kỷ Lục: {sub['diem']:.1f}/10 ({sub['thoi_gian_nop']})"):
                        st.write(f"**Chủ đề:** `{sub.get('chu_de', DEFAULT_TOPIC_NAME)}` | **Trạng thái:** `{sub['trang_thai']}` | **Thời gian chạy:** `{sub['thoi_gian_chay']}`")
                        code_str = sub.get('code_cpp', '')
                        if code_str.strip():
                            st.code(code_str, language='cpp')
                            st.download_button(
                                label=f"📥 Tải file {sanitize_filename(sub['ten_bai'])}.cpp",
                                data=code_str,
                                file_name=f"{sanitize_filename(sub['ten_bai'])}.cpp",
                                mime="text/plain",
                                key=f"st_dl_cpp_{idx}"
                            )
                        else:
                            st.caption("*(Bài nộp này từ phiên bản cũ chưa lưu mã nguồn. Em hãy nộp lại 1 lần để hệ thống lưu code kỷ lục nhé!)*")
                        st.markdown("**📋 Gợi Ý Tối Ưu Từ AI:**")
                        st.markdown(sub['nhan_xet_ai'])
