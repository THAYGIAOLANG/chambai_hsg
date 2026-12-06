import os
import re
import time
import subprocess

def extract_freopen_files(cpp_code):
    """Dò tìm tự động tên file trong lệnh freopen hoặc fopen của mã nguồn C++"""
    inp_files = set()
    out_files = set()
    if not cpp_code:
        return inp_files, out_files
    for m in re.finditer(r'(?:freopen|fopen)\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"', cpp_code):
        fname = m.group(1).strip()
        mode = m.group(2).strip().lower()
        if "r" in mode:
            inp_files.add(fname)
        elif "w" in mode or "a" in mode:
            out_files.add(fname)
    return inp_files, out_files

def cleanup_temp_files(file_list):
    """Dọn dẹp toàn bộ file biên dịch và test tạm để chống tràn RAM/Disk"""
    for f_path in file_list:
        if f_path and f_path not in ["cin", "cout"] and os.path.exists(f_path):
            try:
                os.remove(f_path)
            except Exception:
                pass

def compile_cpp(cpp_file, exec_file):
    if os.name == 'nt' and not exec_file.endswith('.exe'):
        exec_file += '.exe'
    cmd = f'g++ -O2 "{cpp_file}" -o "{exec_file}"'
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            return False, result.stderr
        return True, ""
    except subprocess.TimeoutExpired:
        return False, "Quá thời gian biên dịch (Compile Timeout)."
    except Exception as e:
        return False, str(e)

def run_testcase_smart(exec_file, input_data, inp_candidates, out_candidates, time_limit=1.0):
    """
    Chạy thực thi và đồng bộ I/O thông minh:
    - Tự động xóa toàn bộ file Output cũ trước khi chạy.
    - Ghi input_data vào tất cả các tên file .INP ứng viên (cấu hình đề + dò trong code) và truyền qua stdin.
    - Đọc kết quả từ bất kỳ file .OUT nào được tạo ra; nếu không có thì tự động lấy từ stdout.
    """
    if os.name == 'nt' and not exec_file.endswith('.exe'):
        exec_file += '.exe'

    cmd_run = f'"{os.path.abspath(exec_file)}"' if os.name == 'nt' else f'./{exec_file}'

    for f_out in out_candidates:
        if f_out and f_out not in ["cin", "cout"] and os.path.exists(f_out):
            try:
                os.remove(f_out)
            except Exception:
                pass

    for f_in in inp_candidates:
        if f_in and f_in not in ["cin", "cout"]:
            try:
                with open(f_in, "w", encoding="utf-8") as f:
                    f.write(input_data)
            except Exception:
                pass

    try:
        start_time = time.time()
        process = subprocess.run(
            cmd_run,
            input=input_data,
            capture_output=True,
            text=True,
            shell=True,
            timeout=time_limit
        )
        exec_time = (time.time() - start_time) * 1000

        if process.returncode != 0:
            return "RTE", "", exec_time

        output_res = ""
        for f_out in out_candidates:
            if f_out and f_out not in ["cin", "cout"] and os.path.exists(f_out):
                try:
                    with open(f_out, "r", encoding="utf-8") as f:
                        content = f.read().strip()
                        if content != "":
                            output_res = content
                            break
                except Exception:
                    pass

        if output_res == "":
            output_res = process.stdout.strip()

        return "OK", output_res, exec_time

    except subprocess.TimeoutExpired:
        return "TLE", "", time_limit * 1000
    except Exception as e:
        return "RTE", str(e), 0.0

def execute_generator_script(gen_code, test_id):
    """Thực thi mã Python sinh dữ liệu Input cho Test ID tương ứng"""
    local_scope = {}
    try:
        exec(gen_code, {}, local_scope)
        if "generate_test" in local_scope:
            return str(local_scope["generate_test"](test_id)).strip()
    except Exception:
        pass
    return ""
