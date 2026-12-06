import os
import io
import zipfile
import streamlit as st
from db_firebase import (
    GEMINI_API_KEY,
    DEFAULT_TOPIC_NAME,
    sanitize_text,
    sanitize_filename,
    get_prob_topic,
    get_prob_type,
    group_problems_by_topic,
    db_get,
    db_save,
    get_best_submission_for_problem,
    get_deduplicated_best_submissions,
)
from ai_service import (
    extract_text_from_pdf,
    extract_text_from_docx,
    call_gemini_with_fallback,
    parse_batch_problems_by_tags,
    build_batch_extraction_prompt,
    build_test_generator_prompt,
)

def render_teacher_view():
    if st.session_state['user_role'] != 'teacher':
        st.warning("🔒 **KHU VỰC BẢO MẬT:** Bàn làm việc Giáo viên yêu cầu quyền Quản trị. Vui lòng đăng nhập mật khẩu ở Menu bên trái!")
        return

    st.subheader("👨‍🏫 Bàn Làm Việc Giáo Viên — Quản Lý Đề Thi & Chuyên Đề")
    teacher_tabs = [
        "📂 Quản Lý Đề Thi & Chủ Đề",
        "📚 Nhập File Đề Thi / Chuyên Đề",
        "🗂️ Tạo Chủ Đề & Gom Bài Cũ",
        "💻 Kho Code Tốt Nhất Của HS",
        "✏️ Chỉnh Sửa Chi Tiết Bài",
        "👥 Quản Lý Tài Khoản Học Sinh",
        "⚙️ Cấu Hình Vinh Danh & Thống Kê"
    ]
    curr_tab_idx = st.session_state['active_teacher_tab']
    if curr_tab_idx >= len(teacher_tabs):
        curr_tab_idx = 0

    selected_tab = st.radio(
        "Chọn chức năng làm việc:",
        teacher_tabs,
        index=curr_tab_idx,
        horizontal=True
    )
    st.markdown("---")

    # TAB 0: QUẢN LÝ ĐỀ THI & CHỦ ĐỀ (GOM NHÓM)
    if selected_tab == "📂 Quản Lý Đề Thi & Chủ Đề":
        st.markdown("### 📂 Ngân Hàng Đề Thi & Chuyên Đề Hiện Có")
        col_b1, col_b2, _ = st.columns([1.6, 1.6, 1.8])
        with col_b1:
            if st.button("📚 NHẬP FILE ĐỀ / CHUYÊN ĐỀ MỚI", type="primary", width="stretch"):
                st.session_state['active_teacher_tab'] = 1
                st.rerun()
        with col_b2:
            if st.button("🗂️ TẠO CHỦ ĐỀ TỪ BÀI CŨ", type="secondary", width="stretch"):
                st.session_state['active_teacher_tab'] = 2
                st.rerun()

        grouped_all = group_problems_by_topic(st.session_state['problems_db'])
        if len(grouped_all) == 0:
            st.info("Chưa có Đề thi hoặc Chuyên đề nào. Hãy bấm nút '📚 NHẬP FILE ĐỀ / CHUYÊN ĐỀ MỚI'!")

        for t_idx, (t_name, t_info) in enumerate(grouped_all.items()):
            items_in_topic = t_info["items"]
            visible_cnt = sum(1 for _, p in items_in_topic if p.get('is_visible', True))
            total_cnt = len(items_in_topic)

            if visible_cnt == total_cnt:
                topic_status = f"🟢 ĐANG MỞ ({visible_cnt}/{total_cnt} bài)"
            elif visible_cnt == 0:
                topic_status = f"🔒 ĐANG ẨN TOÀN BỘ ({total_cnt} bài)"
            else:
                topic_status = f"🟡 MỞ MỘT PHẦN ({visible_cnt}/{total_cnt} bài)"

            with st.expander(f"📁 **{t_name}** [{t_info['loai_goi']}] — {topic_status}", expanded=True):
                c_act_t1, c_act_t2, c_act_t3, c_act_t4 = st.columns([1.2, 1.2, 1.6, 1.2])
                with c_act_t1:
                    if st.button("👁️ MỞ CẢ ĐỀ", key=f"show_all_topic_{t_idx}", width="stretch"):
                        for orig_idx, _ in items_in_topic:
                            st.session_state['problems_db'][orig_idx]['is_visible'] = True
                        db_save("problems", st.session_state['problems_db'])
                        st.toast(f"Đã mở công khai toàn bộ: {t_name}!", icon="👁️")
                        st.rerun()
                with c_act_t2:
                    if st.button("🔒 ẨN CẢ ĐỀ", key=f"hide_all_topic_{t_idx}", width="stretch"):
                        for orig_idx, _ in items_in_topic:
                            st.session_state['problems_db'][orig_idx]['is_visible'] = False
                        db_save("problems", st.session_state['problems_db'])
                        st.toast(f"Đã ẩn toàn bộ: {t_name}!", icon="🔒")
                        st.rerun()
                with c_act_t3:
                    new_t_rename = st.text_input("Đổi tên chủ đề:", value=t_name, key=f"rename_input_{t_idx}", label_visibility="collapsed")
                with c_act_t4:
                    if st.button("💾 ĐỔI TÊN", key=f"rename_btn_{t_idx}", width="stretch"):
                        if new_t_rename.strip() and new_t_rename.strip() != t_name:
                            for orig_idx, _ in items_in_topic:
                                st.session_state['problems_db'][orig_idx]['chu_de'] = sanitize_text(new_t_rename.strip())
                            db_save("problems", st.session_state['problems_db'])
                            st.toast("Đã đổi tên chủ đề thành công!", icon="✅")
                            st.rerun()

                st.markdown("---")
                for sub_i, (orig_idx, p) in enumerate(items_in_topic):
                    p_icon = "🟢" if p.get('is_visible', True) else "🔒"
                    col_p1, col_p2, col_p3 = st.columns([3.5, 0.8, 0.8])
                    with col_p1:
                        st.markdown(f"{p_icon} **Bài {sub_i+1}: {p['ten_bai']}** *(Input: `{p['file_inp']}` | Output: `{p['file_out']}`)*")
                    with col_p2:
                        if st.button("✏️ Sửa", key=f"edit_p_{orig_idx}", width="stretch"):
                            st.session_state['selected_problem_id'] = orig_idx
                            st.session_state['active_teacher_tab'] = 4
                            st.rerun()
                    with col_p3:
                        if st.button("🗑️ Xóa", key=f"del_p_{orig_idx}", width="stretch"):
                            removed_name = st.session_state['problems_db'][orig_idx]['ten_bai']
                            st.session_state['problems_db'].pop(orig_idx)
                            db_save("problems", st.session_state['problems_db'])
                            st.toast(f"Đã xóa bài: {removed_name}", icon="🗑️")
                            st.rerun()

    # TAB 1: NHẬP FILE ĐỀ THI / CHUYÊN ĐỀ (TÁCH HÀNG LOẠT)
    elif selected_tab == "📚 Nhập File Đề Thi / Chuyên Đề":
        st.markdown("### 📚 Tải Lên File Đề Thi Hoặc Chuyên Đề (Tự Động Tách Bài & Sinh Test)")
        st.info("💡 Tải lên 1 tệp (`.docx`, `.pdf`, `.txt`) gồm 3–4 bài (Đề thi) hoặc nhiều bài (Chuyên đề). Hệ thống sẽ gom toàn bộ vào chung **1 Chủ đề / Đề thi** để học sinh chọn luyện theo gói.")

        col_meta1, col_meta2 = st.columns([2.2, 1])
        with col_meta1:
            batch_topic_name = st.text_input("📌 Đặt Tên Đề Thi hoặc Chuyên Đề:", placeholder="Ví dụ: Đề thi thử HSG Tỉnh số 01  hoặc  Chuyên đề 2: Số học nguyên tố")
        with col_meta2:
            batch_pkg_type = st.selectbox("🏷️ Phân loại gói bài:", ["🏆 Đề thi / Đề luyện", "📚 Chuyên đề"])

        col_up_doc, col_opt_doc = st.columns([2, 1])
        with col_up_doc:
            topic_file = st.file_uploader("📂 Chọn tệp tài liệu (.docx, .pdf, .txt):", type=["docx", "pdf", "txt"], key="topic_file_uploader")
        with col_opt_doc:
            default_vis_batch = st.selectbox("👁️ Trạng thái sau khi lưu:", ["🔒 ẨN (Để thầy soát lại)", "👁️ HIỆN (Mở cho học sinh ngay)"], index=0)
            auto_gen_cpp = st.checkbox("🤖 Tự viết luôn Code C++ mẫu chuẩn", value=True)

        if topic_file is not None:
            if st.button("⚡ PHÂN TÍCH & TÁCH THÀNH CÁC BÀI TRONG GÓI", type="primary", width="stretch"):
                if not GEMINI_API_KEY:
                    st.error("Chưa cấu hình GEMINI_API_KEY!")
                else:
                    final_topic_label = batch_topic_name.strip()
                    if not final_topic_label:
                        base_name = os.path.splitext(topic_file.name)[0].replace("_", " ")
                        final_topic_label = f"{batch_pkg_type}: {base_name}"

                    with st.spinner("⏳ Đang đọc tệp và nhờ AI Pro bóc tách từng bài, viết code C++ mẫu và bộ sinh test Python..."):
                        try:
                            if topic_file.name.endswith(".pdf"):
                                raw_doc_text = extract_text_from_pdf(topic_file)
                            elif topic_file.name.endswith(".docx"):
                                raw_doc_text = extract_text_from_docx(topic_file)
                            else:
                                raw_doc_text = sanitize_text(topic_file.read().decode("utf-8", errors="ignore"))

                            batch_prompt = build_batch_extraction_prompt(raw_doc_text, auto_gen_cpp)
                            raw_ai_text = call_gemini_with_fallback(batch_prompt, prefer_pro=True)
                            is_vis_flag = (default_vis_batch == "👁️ HIỆN (Mở cho học sinh ngay)")
                            cleaned_batch = parse_batch_problems_by_tags(raw_ai_text, is_vis_flag, final_topic_label, batch_pkg_type)

                            if len(cleaned_batch) == 0:
                                st.error("⚠️ AI không tìm thấy bài tập rõ ràng nào trong tệp này. Thầy kiểm tra lại định dạng tệp nhé!")
                            else:
                                st.session_state['batch_parsed_problems'] = cleaned_batch
                                st.success(f"🎉 Đã bóc tách thành công **{len(cleaned_batch)} bài tập** vào gói **{final_topic_label}**!")
                        except Exception as e:
                            st.error(f"❌ Lỗi trong quá trình phân tích tệp: {e}")

        if len(st.session_state['batch_parsed_problems']) > 0:
            st.markdown("---")
            target_grp_name = st.session_state['batch_parsed_problems'][0]['chu_de']
            st.subheader(f"📋 Xem Trước {len(st.session_state['batch_parsed_problems'])} Bài Thuộc Gói: {target_grp_name}")

            indices_to_remove = []
            for idx, bp in enumerate(st.session_state['batch_parsed_problems']):
                with st.expander(f"📌 Bài {idx+1}: {bp['ten_bai']} ({bp['file_inp']} / {bp['file_out']})", expanded=(idx == 0)):
                    c_b1, c_b2, c_b3 = st.columns([2.5, 1, 0.5])
                    with c_b1:
                        bp['ten_bai'] = st.text_input("Tên bài:", value=bp['ten_bai'], key=f"b_title_{idx}")
                    with c_b2:
                        bp['file_inp'] = st.text_input("File INP:", value=bp['file_inp'], key=f"b_fin_{idx}")
                    with c_b3:
                        st.write(""); st.write("")
                        if st.button("🗑️ Bỏ", key=f"b_del_{idx}", help="Loại bỏ bài này khỏi gói"):
                            indices_to_remove.append(idx)

                    bp['de_bai'] = st.text_area("Nội dung đề bài:", value=bp['de_bai'], height=130, key=f"b_debai_{idx}")

                    cb_s1, cb_s2 = st.columns(2)
                    bp['sample_in_1'] = cb_s1.text_area("Input mẫu:", value=bp['sample_in_1'], height=75, key=f"b_sin_{idx}")
                    bp['sample_out_1'] = cb_s2.text_area("Output mẫu:", value=bp['sample_out_1'], height=75, key=f"b_sout_{idx}")

                    cb_c1, cb_c2 = st.columns(2)
                    bp['code_mau'] = cb_c1.text_area("💻 Code mẫu C++ (AI giải):", value=bp['code_mau'], height=180, key=f"b_cpp_{idx}")
                    bp['gen_code'] = cb_c2.text_area("⚙️ Code Python sinh test (AI viết):", value=bp['gen_code'], height=180, key=f"b_py_{idx}")

            if len(indices_to_remove) > 0:
                for r_idx in sorted(indices_to_remove, reverse=True):
                    st.session_state['batch_parsed_problems'].pop(r_idx)
                st.rerun()

            st.markdown("---")
            col_save_all, col_clear_all = st.columns([3, 1])
            with col_save_all:
                if st.button(f"💾 LƯU GÓI ({len(st.session_state['batch_parsed_problems'])} BÀI) VÀO FIREBASE", type="primary", width="stretch"):
                    start_id = len(st.session_state['problems_db'])
                    for offset, item in enumerate(st.session_state['batch_parsed_problems']):
                        item["id"] = start_id + offset
                        st.session_state['problems_db'].append(item)

                    db_save("problems", st.session_state['problems_db'])
                    count_saved = len(st.session_state['batch_parsed_problems'])
                    st.session_state['batch_parsed_problems'] = []
                    st.session_state['active_teacher_tab'] = 0
                    st.toast(f"🎉 Đã lưu thành công gói {count_saved} bài tập vào Firebase!", icon="✅")
                    st.rerun()
            with col_clear_all:
                if st.button("🧹 HỦY DANH SÁCH", type="secondary", width="stretch"):
                    st.session_state['batch_parsed_problems'] = []
                    st.rerun()

    # TAB 2: TẠO CHỦ ĐỀ & GOM BÀI CŨ
    elif selected_tab == "🗂️ Tạo Chủ Đề & Gom Bài Cũ":
        st.markdown("### 🗂️ Tạo Chủ Đề / Đề Thi Mới & Gom Các Bài Cũ Đã Lưu")
        st.info("💡 Chức năng này giúp thầy gom các bài tập đơn lẻ đã đăng trước đó vào chung một **Chủ đề** hoặc **Đề thi**. Sau khi gom, học sinh sẽ chỉ nhìn thấy Chủ đề / Đề thi mà không còn thấy bài đơn lẻ rời rạc.")

        all_probs = st.session_state['problems_db']
        if len(all_probs) == 0:
            st.warning("Hiện chưa có bài tập nào trong hệ thống.")
        else:
            existing_topics = sorted(list(set(get_prob_topic(p) for p in all_probs)))

            col_c_mode, col_c_type = st.columns([2, 1])
            with col_c_mode:
                topic_action = st.radio("Chọn thao tác:", ["➕ Tạo tên Chủ đề / Đề thi mới", "📂 Thêm bài vào Chủ đề / Đề thi đã có"], horizontal=True)
            with col_c_type:
                new_pkg_type = st.selectbox("Phân loại:", ["📚 Chuyên đề", "🏆 Đề thi / Đề luyện"], key="organize_pkg_type")

            if topic_action == "➕ Tạo tên Chủ đề / Đề thi mới":
                target_topic_name = st.text_input("📌 Nhập tên Chủ đề / Đề thi mới:", placeholder="Ví dụ: Chuyên đề 1: Số học cơ bản  hoặc  Đề luyện tập số 01")
            else:
                target_topic_name = st.selectbox("📂 Chọn Chủ đề / Đề thi đích:", existing_topics)

            st.markdown("#### ✅ Tích chọn các bài muốn đưa vào Chủ đề / Đề thi trên:")
            filter_unassigned = st.checkbox("Chỉ lọc hiển thị các bài chưa phân loại (nằm ở 'Bài tập Luyện tập Chung')", value=False)

            selected_indices = []
            for idx, p in enumerate(all_probs):
                curr_t = get_prob_topic(p)
                if filter_unassigned and curr_t != DEFAULT_TOPIC_NAME:
                    continue

                vis_lbl = "🟢 Đang mở" if p.get('is_visible', True) else "🔒 Đang ẩn"
                chk = st.checkbox(
                    f"**{p['ten_bai']}** — *(Đang thuộc: `{curr_t}` | {vis_lbl})*",
                    key=f"chk_assign_prob_{idx}"
                )
                if chk:
                    selected_indices.append(idx)

            st.markdown("---")
            if st.button(f"💾 GOM {len(selected_indices)} BÀI ĐÃ CHỌN VÀO CHỦ ĐỀ / ĐỀ THI", type="primary", width="stretch"):
                if not target_topic_name or not target_topic_name.strip():
                    st.error("⚠️ Thầy vui lòng nhập tên Chủ đề / Đề thi trước khi lưu!")
                elif len(selected_indices) == 0:
                    st.error("⚠️ Thầy chưa tích chọn bài tập nào!")
                else:
                    clean_topic = sanitize_text(target_topic_name.strip())
                    for idx in selected_indices:
                        st.session_state['problems_db'][idx]['chu_de'] = clean_topic
                        st.session_state['problems_db'][idx]['loai_goi'] = new_pkg_type

                    db_save("problems", st.session_state['problems_db'])
                    st.toast(f"🎉 Đã gom {len(selected_indices)} bài vào '{clean_topic}'!", icon="✅")
                    st.session_state['active_teacher_tab'] = 0
                    st.rerun()

    # TAB 3: KHO CODE KỶ LỤC TỐT NHẤT CỦA HỌC SINH
    elif selected_tab == "💻 Kho Code Tốt Nhất Của HS":
        st.markdown("### 💻 Kho Lưu Trữ & Tải Mã Nguồn Kỷ Lục Tốt Nhất Của Học Sinh")
        all_subs = db_get("submissions", st.session_state['submissions_db'])
        if not isinstance(all_subs, dict):
            all_subs = {}
        st.session_state['submissions_db'] = all_subs

        view_mode = st.radio(
            "Chọn cách tra cứu mã nguồn kỷ lục:",
            ["📁 Tra cứu theo Chủ đề / Đề thi & Bài tập", "👤 Tra cứu theo từng Học sinh"],
            horizontal=True
        )
        st.markdown("---")

        if view_mode == "📁 Tra cứu theo Chủ đề / Đề thi & Bài tập":
            grouped_all = group_problems_by_topic(st.session_state['problems_db'])
            if len(grouped_all) == 0:
                st.info("Chưa có bài tập nào trong hệ thống.")
            else:
                col_f_top, col_f_prob = st.columns([1.5, 2])
                with col_f_top:
                    sel_topic_code = st.selectbox("📂 Chọn Chủ đề / Đề thi:", list(grouped_all.keys()), key="code_vault_topic")
                probs_in_sel = [p for _, p in grouped_all[sel_topic_code]["items"]]
                with col_f_prob:
                    sel_prob_code = st.selectbox("📝 Chọn Bài tập:", [p['ten_bai'] for p in probs_in_sel], key="code_vault_prob")

                records_for_prob = []
                for st_id, sub_list in all_subs.items():
                    best_sub = get_best_submission_for_problem(sub_list, sel_prob_code)
                    if best_sub is not None:
                        records_for_prob.append({
                            "st_id": st_id,
                            "diem": float(best_sub.get('diem', 0.0)),
                            "exec_ms": float(best_sub.get('exec_ms', 999999.0)),
                            "thoi_gian_chay": best_sub.get('thoi_gian_chay', 'N/A'),
                            "thoi_gian_nop": best_sub.get('thoi_gian_nop', 'N/A'),
                            "code_cpp": best_sub.get('code_cpp', ''),
                            "nhan_xet_ai": best_sub.get('nhan_xet_ai', '')
                        })

                records_for_prob.sort(key=lambda x: (-x["diem"], x["exec_ms"]))

                if len(records_for_prob) == 0:
                    st.warning(f"⚠️ Chưa có học sinh nào nộp bài **{sel_prob_code}**.")
                else:
                    col_s_info, col_s_zip = st.columns([2.5, 1.5])
                    with col_s_info:
                        st.success(f"🏆 Có **{len(records_for_prob)} học sinh** đã nộp bài này (Xếp hạng theo Điểm cao nhất $\\rightarrow$ Chạy nhanh nhất):")
                    with col_s_zip:
                        zip_buf = io.BytesIO()
                        has_any_code = False
                        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                            for r in records_for_prob:
                                if r["code_cpp"].strip():
                                    has_any_code = True
                                    fname = f"{sanitize_filename(r['st_id'])}_{sanitize_filename(sel_prob_code)}_{r['diem']:.0f}d.cpp"
                                    zf.writestr(fname, r["code_cpp"])
                        if has_any_code:
                            st.download_button(
                                label="📦 Tải toàn bộ code lớp (.ZIP)",
                                data=zip_buf.getvalue(),
                                file_name=f"Code_{sanitize_filename(sel_prob_code)}.zip",
                                mime="application/zip",
                                width="stretch"
                            )

                    table_rows = [{
                        "Hạng": "🥇 1" if i == 0 else ("🥈 2" if i == 1 else ("🥉 3" if i == 2 else f"{i+1}")),
                        "Học Sinh": r["st_id"],
                        "Điểm Kỷ Lục": f"{r['diem']:.1f} / 10",
                        "Thời Gian Chạy": r["thoi_gian_chay"],
                        "Thời Gian Nộp": r["thoi_gian_nop"],
                        "Trạng Thái Mã Nguồn": "✅ Đã lưu code" if r["code_cpp"].strip() else "⚠️ Bản ghi cũ (chưa có code)"
                    } for i, r in enumerate(records_for_prob)]
                    st.dataframe(table_rows, width="stretch")

                    st.markdown("---")
                    st_options = [f"{r['st_id']} ({r['diem']:.1f}đ - {r['thoi_gian_chay']})" for r in records_for_prob]
                    chosen_opt = st.selectbox("🔍 Chọn học sinh để đọc & tải mã nguồn kỷ lục:", st_options, key="code_vault_st_pick")
                    chosen_rec = records_for_prob[st_options.index(chosen_opt)]

                    c_code_l, c_code_r = st.columns([1.4, 1])
                    with c_code_l:
                        st.markdown(f"**💻 Mã nguồn C++ tốt nhất của `{chosen_rec['st_id']}`:**")
                        if chosen_rec["code_cpp"].strip():
                            st.code(chosen_rec["code_cpp"], language="cpp")
                            st.download_button(
                                label=f"📥 Tải file {sanitize_filename(chosen_rec['st_id'])}_{sanitize_filename(sel_prob_code)}.cpp",
                                data=chosen_rec["code_cpp"],
                                file_name=f"{sanitize_filename(chosen_rec['st_id'])}_{sanitize_filename(sel_prob_code)}.cpp",
                                mime="text/plain",
                                key="vault_dl_single_cpp"
                            )
                        else:
                            st.info("Bản ghi này được nộp từ phiên bản cũ trước khi bật lưu mã nguồn. Khi học sinh nộp lại, code tốt nhất sẽ tự động lưu tại đây.")
                    with c_code_r:
                        st.markdown("**📋 Đánh giá & Gợi ý tối ưu từ AI:**")
                        st.markdown(chosen_rec["nhan_xet_ai"])
        else:
            all_st_list = list(st.session_state['student_accounts'].keys())
            if len(all_st_list) == 0:
                st.info("Chưa có tài khoản học sinh nào.")
            else:
                sel_st_vault = st.selectbox("👤 Chọn Học sinh cần xem kho code kỷ lục:", all_st_list, key="vault_by_student_sel")
                st_best_list = get_deduplicated_best_submissions(all_subs.get(sel_st_vault, []))
                if len(st_best_list) == 0:
                    st.warning(f"⚠️ Học sinh **{sel_st_vault}** chưa có bài nộp nào.")
                else:
                    zip_st_buf = io.BytesIO()
                    has_st_code = False
                    with zipfile.ZipFile(zip_st_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                        for s in st_best_list:
                            if s.get("code_cpp", "").strip():
                                has_st_code = True
                                fname = f"{sanitize_filename(sel_st_vault)}_{sanitize_filename(s['ten_bai'])}_{float(s.get('diem',0)):.0f}d.cpp"
                                zf.writestr(fname, s["code_cpp"])
                    if has_st_code:
                        st.download_button(
                            label=f"📦 Tải toàn bộ bài giải tốt nhất của {sel_st_vault} (.ZIP)",
                            data=zip_st_buf.getvalue(),
                            file_name=f"KhoCode_{sanitize_filename(sel_st_vault)}.zip",
                            mime="application/zip"
                        )

                    for idx_s, s in enumerate(st_best_list):
                        with st.expander(f"📌 {s['ten_bai']} — Điểm kỷ lục: {float(s.get('diem',0)):.1f}/10 ({s.get('thoi_gian_chay', 'N/A')})", expanded=(idx_s == 0)):
                            st.caption(f"Chủ đề: `{s.get('chu_de', DEFAULT_TOPIC_NAME)}` | Nộp lúc: `{s.get('thoi_gian_nop', 'N/A')}`")
                            if s.get("code_cpp", "").strip():
                                st.code(s["code_cpp"], language="cpp")
                                st.download_button(
                                    label=f"📥 Tải {sanitize_filename(s['ten_bai'])}.cpp",
                                    data=s["code_cpp"],
                                    file_name=f"{sanitize_filename(sel_st_vault)}_{sanitize_filename(s['ten_bai'])}.cpp",
                                    mime="text/plain",
                                    key=f"vault_st_dl_{sel_st_vault}_{idx_s}"
                                )
                            else:
                                st.caption("*(Bản ghi cũ chưa có mã nguồn)*")
                            st.markdown(s.get("nhan_xet_ai", ""))

    # TAB 4: CHỈNH SỬA CHI TIẾT BÀI TRONG GÓI
    elif selected_tab == "✏️ Chỉnh Sửa Chi Tiết Bài":
        all_probs = st.session_state['problems_db']
        if len(all_probs) == 0:
            st.info("Chưa có bài tập nào trong hệ thống.")
        else:
            prob_select_labels = [f"[{get_prob_topic(p)}] — {p['ten_bai']}" for p in all_probs]
            default_edit_idx = st.session_state.get('selected_problem_id', 0)
            if default_edit_idx < 0 or default_edit_idx >= len(all_probs):
                default_edit_idx = 0

            chosen_edit_lbl = st.selectbox("🎯 Chọn bài cần chỉnh sửa nội dung / code mẫu / sinh test:", prob_select_labels, index=default_edit_idx)
            edit_id = prob_select_labels.index(chosen_edit_lbl)
            curr_p = all_probs[edit_id]

            st.markdown("---")
            col_e1, col_e2, col_e3 = st.columns([2, 1.5, 1])
            with col_e1:
                ten_bai_val = st.text_input("📌 Tên Bài Tập:", value=curr_p['ten_bai'])
            with col_e2:
                chu_de_val = st.text_input("📂 Thuộc Chủ Đề / Đề Thi:", value=get_prob_topic(curr_p))
            with col_e3:
                loai_goi_val = st.selectbox("🏷️ Loại Gói:", ["📚 Chuyên đề", "🏆 Đề thi / Đề luyện"], index=0 if get_prob_type(curr_p) == "📚 Chuyên đề" else 1)

            col_t2, col_t3, col_f1, col_f2 = st.columns([1.3, 1.2, 1, 1])
            with col_t2:
                io_mode_val = st.selectbox("⚙️ Nhập / Xuất:", ["Đọc/Ghi Tệp (.INP / .OUT)", "Nhập/Xuất Chuẩn (cin / cout)"], index=0 if curr_p['io_mode'] == "Đọc/Ghi Tệp (.INP / .OUT)" else 1)
            with col_t3:
                vis_option = st.selectbox("👁️ Hiển Thị:", ["👁️ HIỆN", "🔒 ẨN"], index=0 if curr_p.get('is_visible', True) else 1)
                is_visible_val = (vis_option == "👁️ HIỆN")
            with col_f1:
                file_inp_val = st.text_input("📥 Tệp Vào:", value=curr_p['file_inp']) if io_mode_val == "Đọc/Ghi Tệp (.INP / .OUT)" else "cin"
            with col_f2:
                file_out_val = st.text_input("📤 Tệp Ra:", value=curr_p['file_out']) if io_mode_val == "Đọc/Ghi Tệp (.INP / .OUT)" else "cout"

            de_bai_val = st.text_area("📝 Nội dung Đề bài & Giới hạn:", value=curr_p['de_bai'], height=180)

            c1, c2 = st.columns(2)
            in_sample = c1.text_area("📥 Input Mẫu:", value=curr_p.get('sample_in_1', ''), height=85)
            out_sample = c2.text_area("📤 Output Mẫu:", value=curr_p.get('sample_out_1', ''), height=85)

            code_mau_val = st.text_area("💻 Code C++ Mẫu Chuẩn:", value=curr_p.get('code_mau', ''), height=180)

            gen_widget_key = f"gen_code_editor_{edit_id}"
            if gen_widget_key not in st.session_state:
                st.session_state[gen_widget_key] = curr_p.get('gen_code', '')

            if st.button("🤖 NHỜ AI VIẾT LẠI MÃ PYTHON SINH TEST CHO BÀI NÀY", width="stretch"):
                if not GEMINI_API_KEY:
                    st.error("Chưa cấu hình GEMINI_API_KEY!")
                else:
                    with st.spinner("🤖 AI Pro đang viết lại mã sinh test..."):
                        try:
                            ai_gen_prompt = build_test_generator_prompt(de_bai_val, in_sample)
                            raw_text = call_gemini_with_fallback(ai_gen_prompt, prefer_pro=True)
                            code_cleaned = raw_text.replace("```python", "").replace("```", "").strip()
                            st.session_state[gen_widget_key] = code_cleaned
                            st.toast("✅ Đã cập nhật mã sinh test!", icon="🤖")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Lỗi gọi AI: {e}")

            gen_code_val = st.text_area("⚙️ Mã nguồn Python sinh Test:", key=gen_widget_key, height=200)

            if st.button("💾 LƯU THAY ĐỔI BÀI TẬP VÀO FIREBASE", type="primary", width="stretch"):
                st.session_state['problems_db'][edit_id] = {
                    "id": edit_id,
                    "ten_bai": sanitize_text(ten_bai_val),
                    "chu_de": sanitize_text(chu_de_val.strip() or DEFAULT_TOPIC_NAME),
                    "loai_goi": loai_goi_val,
                    "io_mode": io_mode_val,
                    "file_inp": sanitize_text(file_inp_val),
                    "file_out": sanitize_text(file_out_val),
                    "is_visible": is_visible_val,
                    "de_bai": sanitize_text(de_bai_val),
                    "sample_in_1": sanitize_text(in_sample),
                    "sample_out_1": sanitize_text(out_sample),
                    "gen_code": sanitize_text(gen_code_val),
                    "code_mau": sanitize_text(code_mau_val)
                }
                db_save("problems", st.session_state['problems_db'])
                if gen_widget_key in st.session_state:
                    del st.session_state[gen_widget_key]
                st.toast("🎉 Đã lưu thay đổi bài tập thành công!", icon="✅")
                st.session_state['active_teacher_tab'] = 0
                st.rerun()

    # TAB 5: QUẢN LÝ TÀI KHOẢN HỌC SINH
    elif selected_tab == "👥 Quản Lý Tài Khoản Học Sinh":
        st.markdown("### 👤 Quản Lý Tài Khoản Học Sinh Nội Bộ (Đồng Bộ Đám Mây)")
        col_add_acc, col_edit_acc = st.columns([1, 1])
        with col_add_acc:
            st.caption("➕ **Tạo Tài Khoản Học Sinh Mới:**")
            new_u = st.text_input("Tên đăng nhập mới:", key="add_user")
            new_p = st.text_input("Mật khẩu mới:", type="password", key="add_pass")
            if st.button("🔑 CẤP TÀI KHOẢN MỚI", type="primary", width="stretch"):
                if new_u and new_p:
                    clean_u = sanitize_text(new_u)
                    clean_p = sanitize_text(new_p)
                    if clean_u in st.session_state['student_accounts']:
                        st.error("Tên đăng nhập này đã tồn tại!")
                    else:
                        st.session_state['student_accounts'][clean_u] = clean_p
                        db_save("accounts", st.session_state['student_accounts'])
                        st.toast(f"✅ Đã cấp tài khoản cho: {clean_u}!", icon="🎉")
                        st.rerun()
                else:
                    st.error("Vui lòng điền đủ Username và Password!")

        with col_edit_acc:
            st.caption("🛠️ **Chỉnh Sửa / Cấp Lại Mật Khẩu:**")
            acc_list = list(st.session_state['student_accounts'].keys())
            if len(acc_list) > 0:
                selected_acc = st.selectbox("Chọn tài khoản cần sửa:", acc_list)
                current_pass = st.session_state['student_accounts'][selected_acc]
                mod_pass = st.text_input(f"Mật khẩu mới cho ({selected_acc}):", value=current_pass)
                c_btn1, c_btn2 = st.columns(2)
                with c_btn1:
                    if st.button("💾 ĐỔI MẬT KHẨU", width="stretch"):
                        st.session_state['student_accounts'][selected_acc] = sanitize_text(mod_pass)
                        db_save("accounts", st.session_state['student_accounts'])
                        st.toast(f"✅ Đã đổi mật khẩu cho {selected_acc}!", icon="🔑")
                        st.rerun()
                with c_btn2:
                    if st.button(f"🗑️ XÓA {selected_acc}", type="secondary", width="stretch"):
                        del st.session_state['student_accounts'][selected_acc]
                        db_save("accounts", st.session_state['student_accounts'])
                        st.toast(f"🗑️ Đã xóa tài khoản {selected_acc}!", icon="🎉")
                        st.rerun()

        st.markdown("---")
        st.caption("📋 **Danh sách tất cả tài khoản học sinh đã cấp:**")
        acc_data = [{"STT": idx+1, "Tên Đăng Nhập": u, "Mật Khẩu": p} for idx, (u, p) in enumerate(st.session_state['student_accounts'].items())]
        st.dataframe(acc_data, width="stretch")

    # TAB 6: CẤU HÌNH VINH DANH & THỐNG KÊ
    else:
        st.markdown("### ⚙️ Cấu Hình Vinh Danh Trang Chủ & Báo Cáo Thống Kê")
        all_subs = db_get("submissions", st.session_state['submissions_db'])
        if not isinstance(all_subs, dict):
            all_subs = {}
        st.session_state['submissions_db'] = all_subs

        col_cfg1, col_cfg2 = st.columns([2, 1])
        with col_cfg1:
            st.caption("🏆 **Cấu hình Bảng Vinh Danh Học Sinh Tích Cực ở Trang Chủ:**")
            current_top = st.session_state.get('top_display_count', 3)
            new_top_count = st.number_input("Số lượng Top học sinh hiển thị ở Trang chủ (Ví dụ: 2, 3, 4, 5...):", min_value=1, max_value=10, value=current_top)
        with col_cfg2:
            st.write(""); st.write("")
            if st.button("💾 LƯU CẤU HÌNH VINH DANH", type="primary", width="stretch"):
                st.session_state['top_display_count'] = int(new_top_count)
                db_save("top_count", int(new_top_count))
                st.toast(f"✅ Đã lưu cấu hình vinh danh Top {new_top_count} Học sinh!", icon="🏆")
                st.rerun()

        st.markdown("---")
        stat_mode = st.selectbox("🎯 Chọn góc nhìn thống kê nâng cao:", ["1. 🏆 Bảng Xếp Hạng Tổng Sắp Cả Lớp (Leaderboard)", "2. 👤 Thống kê chi tiết theo TÊN HỌC SINH", "3. 📝 Thống kê chi tiết theo ĐỀ BÀI TẬP"])
        st.markdown("---")

        if "1. 🏆 Bảng Xếp Hạng" in stat_mode:
            st.markdown("### 🏆 Bảng Xếp Hạng Đội Tuyển Tích Cực (Kỷ Lục Điểm Tối Ưu)")
            all_st_accounts = list(st.session_state['student_accounts'].keys())
            if len(all_st_accounts) == 0:
                st.info("Chưa có học sinh nào trong hệ thống.")
            else:
                leaderboard = []
                for st_id in all_st_accounts:
                    best_subs = get_deduplicated_best_submissions(all_subs.get(st_id, []))
                    total_score = sum(float(s.get('diem', 0.0)) for s in best_subs)
                    ac_count = sum(1 for s in best_subs if float(s.get('diem', 0.0)) == 10.0)
                    num_done = len(best_subs)
                    avg_sc = (total_score / num_done) if num_done > 0 else 0.0

                    leaderboard.append({
                        "Học Sinh": st_id,
                        "Số Bài AC (10/10)": ac_count,
                        "Số Bài Đã Giải": num_done,
                        "Tổng Điểm Tích Lũy": total_score,
                        "Điểm Trung Bình": avg_sc
                    })

                leaderboard.sort(key=lambda x: (x["Số Bài AC (10/10)"], x["Tổng Điểm Tích Lũy"], x["Điểm Trung Bình"]), reverse=True)
                lb_display = [{
                    "Hạng": "🥇 1" if i == 0 else ("🥈 2" if i == 1 else ("🥉 3" if i == 2 else f"{i+1}")),
                    "Tên Học Sinh": item["Học Sinh"],
                    "Số Bài 10/10 (AC)": item["Số Bài AC (10/10)"],
                    "Tổng Điểm": f"{item['Tổng Điểm Tích Lũy']:.1f}",
                    "Điểm Trung Bình": f"{item['Điểm Trung Bình']:.1f} / 10",
                    "Số Bài Đã Làm": item["Số Bài Đã Giải"]
                } for i, item in enumerate(leaderboard)]
                st.dataframe(lb_display, width="stretch")

        elif "2. 👤 Thống kê" in stat_mode:
            st.markdown("### 👤 Báo Cáo Kỷ Lục Lời Giải Của Học Sinh")
            all_student_list = list(st.session_state['student_accounts'].keys())
            if len(all_student_list) == 0:
                st.info("Chưa có tài khoản học sinh nào được cấp.")
            else:
                selected_st = st.selectbox("🎯 Chọn Học Sinh Cần Kiểm Tra:", all_student_list)
                st_subs = get_deduplicated_best_submissions(all_subs.get(selected_st, []))
                total_probs_db = len(st.session_state['problems_db'])
                perfect_count = sum(1 for s in st_subs if float(s.get('diem', 0.0)) == 10.0)
                avg_score = (sum(float(s.get('diem', 0.0)) for s in st_subs) / len(st_subs)) if len(st_subs) > 0 else 0.0

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Số Bài Đã Giải", f"{len(st_subs)}/{total_probs_db} Bài")
                c2.metric("Số Bài Đạt 10/10", f"{perfect_count} Bài")
                c3.metric("Điểm Trung Bình", f"{avg_score:.1f}/10")
                c4.metric("Lần Nộp Kỷ Lục", f"{len(st_subs)} Bài")

                st.markdown("---")
                if len(st_subs) == 0:
                    st.warning(f"⚠️ Học sinh **{selected_st}** chưa nộp bài tập nào.")
                else:
                    st.markdown(f"#### 🏆 Kỷ Lục Lời Giải Tốt Nhất Của ({selected_st}):")
                    summary_table = [{"Chủ Đề": info.get('chu_de', DEFAULT_TOPIC_NAME), "Tên Bài Tập": info['ten_bai'], "Điểm Cao Nhất": f"{float(info['diem']):.1f}/10", "Thời Gian Chạy": info.get('thoi_gian_chay', 'N/A'), "Thời Gian Nộp": info.get('thoi_gian_nop', 'N/A')} for info in st_subs]
                    st.dataframe(summary_table, width="stretch")

                    st.markdown("---")
                    st.markdown(f"#### 🔍 Soi Mã Nguồn C++ Tối Ưu Của ({selected_st}):")
                    prob_titles_st = [s['ten_bai'] for s in st_subs]
                    selected_prob_to_view = st.selectbox("Chọn bài tập muốn xem code:", prob_titles_st)
                    chosen_sub = next(s for s in st_subs if s['ten_bai'] == selected_prob_to_view)

                    col_c1, col_c2 = st.columns([1, 1])
                    with col_c1:
                        st.markdown(f"**💻 Mã Nguồn C++ Kỷ Lục ({float(chosen_sub.get('diem', 0.0)):.1f}/10):**")
                        st.code(chosen_sub.get('code_cpp', '// Không có mã nguồn'), language='cpp')
                    with col_c2:
                        st.markdown("**📋 Phân Tích Thuật Toán Từ AI:**")
                        st.markdown(chosen_sub.get('nhan_xet_ai', ''))

        else:
            if len(st.session_state['problems_db']) == 0:
                st.info("Chưa có bài tập nào để thống kê.")
            else:
                prob_titles = [p['ten_bai'] for p in st.session_state['problems_db']]
                selected_prob_title = st.selectbox("🎯 Chọn Bài Tập Cần Theo Dõi Kết Quả:", prob_titles)
                st.markdown("---")
                student_summary = []
                for st_id, sub_list in all_subs.items():
                    best_sub = get_best_submission_for_problem(sub_list, selected_prob_title)
                    if best_sub is not None:
                        student_summary.append({
                            "Học Sinh": st_id,
                            "Điểm Cao Nhất": float(best_sub.get('diem', 0.0)),
                            "exec_ms": float(best_sub.get('exec_ms', 999999.0)),
                            "Thời Gian Chạy": best_sub.get('thoi_gian_chay', 'N/A'),
                            "Thời Gian Nộp Kỷ Lục": best_sub.get('thoi_gian_nop', 'N/A'),
                            "best_code": best_sub.get('code_cpp', '// Không có mã nguồn'),
                            "best_feedback": best_sub.get('nhan_xet_ai', '')
                        })
                student_summary.sort(key=lambda x: (-x["Điểm Cao Nhất"], x["exec_ms"]))

                if len(student_summary) == 0:
                    st.warning(f"⚠️ Chưa có học sinh nào nộp bài **{selected_prob_title}**.")
                else:
                    st.success(f"📈 **Có {len(student_summary)} học sinh đã giải thành công bài này:**")
                    table_display = [{"STT": i+1, "Tên Học Sinh": s["Học Sinh"], "Điểm Kỷ Lục": f"{s['Điểm Cao Nhất']:.1f}/10.0", "Thời Gian Chạy": s["Thời Gian Chạy"], "Thời Gian Nộp": s["Thời Gian Nộp Kỷ Lục"]} for i, s in enumerate(student_summary)]
                    st.dataframe(table_display, width="stretch")

                    st.markdown("---")
                    st.markdown("### 🔍 Xem Chi Tiết Mã Nguồn C++ Kỷ Lục Của Từng Học Sinh")
                    st_names = [s["Học Sinh"] for s in student_summary]
                    chosen_st = st.selectbox("👤 Chọn Học Sinh Cần Kiểm Tra Code:", st_names)
                    st_info = next(s for s in student_summary if s["Học Sinh"] == chosen_st)

                    col_code_view, col_detail_view = st.columns([1, 1])
                    with col_code_view:
                        st.markdown(f"#### 💻 Code C++ Kỷ Lục ({st_info['Điểm Cao Nhất']:.1f}/10):")
                        st.code(st_info['best_code'], language='cpp')
                    with col_detail_view:
                        st.markdown("#### 📋 Báo Cáo Phân Tích Từ AI:")
                        st.markdown(st_info['best_feedback'])
