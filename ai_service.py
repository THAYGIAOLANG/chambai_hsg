import re
import time
import json
from pypdf import PdfReader
import docx
from google import genai
from db_firebase import GEMINI_API_KEY, sanitize_text

def extract_text_from_pdf(pdf_file):
    reader = PdfReader(pdf_file)
    text = ""
    for page in reader.pages:
        extracted = page.extract_text()
        if extracted:
            text += extracted + "\n"
    return sanitize_text(text)

def extract_text_from_docx(docx_file):
    doc = docx.Document(docx_file)
    full_text = []
    for block in doc.element.body:
        if block.tag.endswith('p'):
            p_text = "".join(block.itertext()).strip()
            if p_text:
                full_text.append(p_text)
        elif block.tag.endswith('tbl'):
            full_text.append("\n[BẢNG VÍ DỤ]:")
            for row in block.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tr'):
                cells = ["".join(c.itertext()).strip() for c in row.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tc')]
                full_text.append(" | ".join(cells))
            full_text.append("[HẾT BẢNG]\n")
    return sanitize_text("\n".join(full_text))

def call_gemini_with_fallback(prompt_content, prefer_pro=False):
    """Tự động gọi Gemini với cơ chế thử lại và chuyển model dự phòng (tự động bỏ qua model bị 404/ngừng hỗ trợ)"""
    client = genai.Client(api_key=GEMINI_API_KEY)
    if prefer_pro:
        models_to_try = ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    else:
        models_to_try = ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    last_err = ""

    for model_name in models_to_try:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt_content
                )
                if response and response.text:
                    return response.text
            except Exception as e:
                last_err = str(e)
                # Nếu model bị ngừng hỗ trợ / không tồn tại (404), chuyển ngay sang model dự phòng tiếp theo
                if "404" in last_err or "NOT_FOUND" in last_err:
                    break
                # Nếu máy chủ quá tải hoặc chạm giới hạn tốc độ tạm thời, chờ 1.5s rồi thử lại
                if "503" in last_err or "UNAVAILABLE" in last_err or "429" in last_err:
                    time.sleep(1.5)
                    continue
                raise e
    raise Exception(f"Không thể gọi máy chủ AI (đã thử hết các model dự phòng). Chi tiết: {last_err}")

def parse_batch_problems_by_tags(raw_text, is_vis_flag, topic_name, pkg_type):
    """Bóc tách danh sách bài tập theo thẻ phân tách để tránh tuyệt đối lỗi ký tự \ trong LaTeX và C++"""
    blocks = raw_text.split("===BAI_MOI===")
    parsed_items = []
    for blk in blocks:
        blk = blk.strip()
        if not blk or "[TEN_BAI]" not in blk:
            continue

        def extract_tag(tag_name, text):
            pattern = rf"\[{tag_name}\](.*?)\[/{tag_name}\]"
            m = re.search(pattern, text, re.DOTALL)
            return m.group(1).strip() if m else ""

        ten_bai = extract_tag("TEN_BAI", blk)
        io_raw = extract_tag("IO_MODE", blk)
        io_mode = "Đọc/Ghi Tệp (.INP / .OUT)" if "Tệp" in io_raw or "INP" in io_raw else "Nhập/Xuất Chuẩn (cin / cout)"
        file_inp = extract_tag("FILE_INP", blk) or ("BAILAM.INP" if io_mode == "Đọc/Ghi Tệp (.INP / .OUT)" else "cin")
        file_out = extract_tag("FILE_OUT", blk) or ("BAILAM.OUT" if io_mode == "Đọc/Ghi Tệp (.INP / .OUT)" else "cout")
        de_bai = extract_tag("DE_BAI", blk)
        sample_in = extract_tag("SAMPLE_IN", blk)
        sample_out = extract_tag("SAMPLE_OUT", blk)

        gen_code = extract_tag("GEN_CODE", blk).replace("```python", "").replace("```", "").strip()
        code_mau = extract_tag("CODE_MAU", blk).replace("```cpp", "").replace("```c++", "").replace("```", "").strip()

        if ten_bai:
            parsed_items.append({
                "ten_bai": sanitize_text(ten_bai),
                "chu_de": sanitize_text(topic_name),
                "loai_goi": pkg_type,
                "io_mode": io_mode,
                "file_inp": sanitize_text(file_inp),
                "file_out": sanitize_text(file_out),
                "is_visible": is_vis_flag,
                "de_bai": sanitize_text(de_bai),
                "sample_in_1": sanitize_text(sample_in),
                "sample_out_1": sanitize_text(sample_out),
                "gen_code": sanitize_text(gen_code),
                "code_mau": sanitize_text(code_mau)
            })
    return parsed_items

def generate_student_feedback(prob_desc, passed_tests, calculated_score, test_results_detail, student_code):
    """Chẩn đoán & phân tích chuyên sâu bài làm C++ của học sinh theo chuẩn đội tuyển HSG"""
    prompt_text = f"""
    Bạn là Huấn luyện viên trưởng đội tuyển HSG Tin học (C++). Hãy chẩn đoán và phân tích chuyên sâu bài làm của học sinh dựa trên đề bài và kết quả chạy 5 bộ test thực nghiệm (gồm test mẫu, test biên, test bẫy và test giới hạn lớn N):

    [ĐỀ BÀI & GIỚI HẠN]:
    {prob_desc}

    [KẾT QUẢ CHẤM THỰC TẾ]: {passed_tests}/5 test đạt ({calculated_score}/10.0 điểm).
    [CHI TIẾT TỪNG TEST]:
    {json.dumps(test_results_detail, ensure_ascii=False)}

    [MÃ NGUỒN HỌC SINH]:
    ```cpp
    {student_code}
    ```

    YÊU CẦU PHÂN TÍCH CHUYÊN SÂU (Trình bày súc tích, rõ ràng, chuẩn thuật ngữ Tin học):
    * **🔍 Đánh giá độ phức tạp & Đối chiếu giới hạn:** Xác định độ phức tạp thời gian $O(...)$ và bộ nhớ $O(...)$ của bài làm hiện tại; chỉ rõ có vượt quá giới hạn thời gian (TLE) ở test lớn nhất hay không.
    * **⚠️ Bắt lỗi logic, bẫy biên & kiểu dữ liệu:** Chỉ rõ nguyên nhân cụ thể nếu bị WA/TLE/RTE (ví dụ: tràn số `int` cần đổi sang `long long`, sai trường hợp biên $N=1$, thiếu `ios_base::sync_with_stdio(false)`...).
    * **💡 Chiến lược tối ưu đạt 10/10:** Đề xuất hướng cải tiến thuật toán hoặc cấu trúc dữ liệu (VD: Mảng cộng dồn, Tìm kiếm nhị phân, Quy hoạch động, Hai con trỏ...) để đạt điểm tối đa.
    """
    clean_prompt = sanitize_text(prompt_text)
    try:
        return call_gemini_with_fallback(clean_prompt, prefer_pro=True)
    except Exception:
        return "* **🔍 Đánh giá thuật toán:** Cần kiểm tra kỹ độ phức tạp ở các test dữ liệu lớn.\n* **💡 Hướng tối ưu:** Tối ưu cấu trúc dữ liệu và dùng kiểu `long long` tránh tràn số."

def build_batch_extraction_prompt(raw_doc_text, auto_gen_cpp=True):
    """Tạo prompt bóc tách hàng loạt đề thi / chuyên đề"""
    cpp_instruction = """
    [CODE_MAU]
    Viết mã nguồn C++ hoàn chỉnh, tối ưu (sử dụng freopen theo đúng FILE_INP và FILE_OUT nếu đọc/ghi tệp, dùng long long tránh tràn số) giải đúng 100% bài toán.
    [/CODE_MAU]
    """ if auto_gen_cpp else "[CODE_MAU][/CODE_MAU]"

    return f"""
    Bạn là chuyên gia ra đề thi Học sinh giỏi Tin học. Dưới đây là nội dung một đề thi hoặc tài liệu chuyên đề chứa NHIỀU BÀI TẬP.
    Hãy đọc toàn bộ tài liệu, phân tách chính xác thành TỪNG BÀI TẬP ĐƠN LẺ.
    Với MỖI BÀI TẬP, hãy xuất theo đúng khuôn mẫu thẻ phân tách sau (không dùng định dạng JSON):

    ===BAI_MOI===
    [TEN_BAI]Tên bài tập (VD: BÀI 1. TỔNG NGUYÊN TỐ)[/TEN_BAI]
    [IO_MODE]Đọc/Ghi Tệp (.INP / .OUT) hoặc Nhập/Xuất Chuẩn (cin / cout)[/IO_MODE]
    [FILE_INP]Tên file INP viết hoa (hoặc cin)[/FILE_INP]
    [FILE_OUT]Tên file OUT viết hoa (hoặc cout)[/FILE_OUT]
    [DE_BAI]
    Toàn bộ nội dung mô tả đề bài, dữ liệu vào/ra, giới hạn (định dạng Markdown sạch sẽ, công thức toán học bọc trong dấu $...$). Không bao gồm phần ví dụ.
    [/DE_BAI]
    [SAMPLE_IN]Dữ liệu Input của ví dụ 1 (chỉ lấy dữ liệu thô)[/SAMPLE_IN]
    [SAMPLE_OUT]Dữ liệu Output của ví dụ 1 (chỉ lấy dữ liệu thô)[/SAMPLE_OUT]
    [GEN_CODE]
    Viết mã nguồn Python thuần túy chứa hàm generate_test(test_id) trả về chuỗi String Input tương ứng giới hạn đề bài:
    - test_id = 1: Giống hệt SAMPLE_IN
    - test_id = 2: Test biên cực tiểu / trường hợp đặc biệt
    - test_id = 3: Test ngẫu nhiên trung bình
    - test_id = 4: Test bẫy thuật toán / số lớn
    - test_id = 5: Test tối đa giới hạn N của đề bài
    [/GEN_CODE]
    {cpp_instruction}

    [NỘI DUNG TÀI LIỆU]:
    {raw_doc_text}
    """

def build_test_generator_prompt(de_bai_val, in_sample):
    """Tạo prompt nhờ AI viết lại mã sinh test Python cho 1 bài"""
    return f"""
    Viết MÃ NGUỒN PYTHON chứa hàm `generate_test(test_id)` trả về chuỗi String Input tương ứng:
    - test_id = 1: Test ví dụ mẫu nhỏ
    - test_id = 2: Test biên cực tiểu
    - test_id = 3: Test ngẫu nhiên trung bình
    - test_id = 4: Test đặc biệt / bẫy thuật toán
    - test_id = 5: Test tối đa giới hạn N của đề bài

    [ĐỀ BÀI]: {de_bai_val}
    [INPUT MẪU]: {in_sample}

    CHỈ TRẢ VỀ DUY NHẤT ĐOẠN CODE PYTHON:
    """
