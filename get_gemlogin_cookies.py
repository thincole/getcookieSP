import json
import urllib.request
import urllib.error
import subprocess
import re
import time
import csv
import sys
import os
from datetime import datetime

# Reconfigure stdout/stderr to support Unicode (Vietnamese prints) on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')


# Import websocket (required for CDP communication)
try:
    import websocket
except ImportError:
    print("Error: 'websocket-client' package is required. Please install it using: pip install websocket-client")
    sys.exit(1)

# API Config
GEMLOGIN_API = "http://127.0.0.1:1010"

def find_gemlogin_executable():
    """Tìm đường dẫn thực thi của Gemlogin trên máy tính"""
    candidates = [
        r'C:\Program Files\Gemlogin\Gemlogin.exe',
        os.path.expandvars(r'%PROGRAMFILES%\Gemlogin\Gemlogin.exe'),
        os.path.expandvars(r'%PROGRAMFILES(X86)%\Gemlogin\Gemlogin.exe'),
        os.path.expandvars(r'%LOCALAPPDATA%\Programs\Gemlogin\Gemlogin.exe'),
        os.path.expandvars(r'%LOCALAPPDATA%\Gemlogin\Gemlogin.exe'),
        r'C:\Gemlogin\Gemlogin.exe',
        r'D:\Gemlogin\Gemlogin.exe',
        r'E:\Gemlogin\Gemlogin.exe',
        r'F:\Gemlogin\Gemlogin.exe',
    ]
    for p in candidates:
        if p and os.path.exists(p) and os.path.isfile(p):
            return p
            
    shortcuts = [
        os.path.expandvars(r'%PUBLIC%\Desktop\Gemlogin.lnk'),
        os.path.expandvars(r'%USERPROFILE%\Desktop\Gemlogin.lnk'),
        os.path.expandvars(r'%PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs\Gemlogin\Gemlogin.lnk'),
    ]
    for sc in shortcuts:
        if os.path.exists(sc):
            return sc
            
    return None

def is_gemlogin_running():
    """Kiểm tra xem tiến trình Gemlogin.exe có đang chạy không"""
    try:
        res = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Gemlogin.exe', '/NH'], capture_output=True, text=True, errors='ignore')
        return 'gemlogin.exe' in res.stdout.lower()
    except Exception:
        return False

def is_gemlogin_api_ready():
    """Kiểm tra API cục bộ của Gemlogin (127.0.0.1:1010) đã sẵn sàng nhận kết nối và trả về dữ liệu hợp lệ chưa"""
    try:
        req = urllib.request.Request(f"{GEMLOGIN_API}/api/profiles?per_page=1", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            if resp.status == 200:
                body = json.loads(resp.read().decode('utf-8'))
                return body.get('success') is True
    except Exception:
        return False
    return False

def ensure_gemlogin_running(logger_callback=None):
    """
    Tự động quét xem Gemlogin đã chạy chưa:
    - Nếu đã chạy và API sẵn sàng: bỏ qua
    - Nếu tiến trình đang chạy nhưng API chưa mở: đợi API sẵn sàng
    - Nếu chưa chạy: tự động khởi chạy Gemlogin và đợi API sẵn sàng
    """
    def _log(msg):
        if logger_callback:
            logger_callback(msg)
        else:
            print(msg)

    # 1. Nếu API đã sẵn sàng: Bỏ qua
    if is_gemlogin_api_ready():
        _log("ℹ️ Gemlogin đã mở và API sẵn sàng.")
        return True, "Gemlogin đã chạy sẵn và API đã mở."

    # 2. Kiểm tra xem tiến trình Gemlogin.exe có đang chạy không
    process_running = is_gemlogin_running()
    
    if not process_running:
        exe_path = find_gemlogin_executable()
        if not exe_path:
            _log("⚠️ Không tìm thấy file Gemlogin.exe. Vui lòng mở Gemlogin thủ công.")
            return False, "Không tìm thấy file Gemlogin.exe."
            
        _log(f"🚀 Phát hiện Gemlogin chưa chạy. Đang tự động mở: {exe_path}...")
        try:
            if exe_path.endswith('.lnk'):
                os.startfile(exe_path)
            else:
                subprocess.Popen([exe_path], close_fds=True)
        except Exception as e:
            _log(f"❌ Không thể khởi động Gemlogin: {e}")
            return False, f"Lỗi khởi chạy: {e}"
    else:
        _log("ℹ️ Tiến trình Gemlogin đang mở. Đang chờ API sẵn sàng...")

    # 3. Đợi Gemlogin và API cục bộ (cổng 1010) khởi động hoàn tất
    _log("⏳ Đang đợi Gemlogin khởi động và kích hoạt API cục bộ (127.0.0.1:1010)...")
    max_wait = 45  # tối đa 45 giây cho các máy khởi động chậm
    start_time = time.time()
    while time.time() - start_time < max_wait:
        if is_gemlogin_api_ready():
            _log("✅ Gemlogin đã khởi động và API (cổng 1010) đã sẵn sàng!")
            # Nghỉ thêm 2 giây để SQLite và giao diện Gemlogin ổn định hoàn toàn
            time.sleep(2)
            return True, "Gemlogin đã sẵn sàng."
        time.sleep(1.5)

    _log("⚠️ Đã khởi động Gemlogin nhưng API chưa phản hồi kịp. Bạn có thể bấm nút '🔄 TẢI LẠI PROFILE' sau khi Gemlogin load xong.")
    return False, "Hết thời gian chờ API Gemlogin."

# Target Shopee domains
SHOPEE_DOMAINS = [
    "shopee.vn",
    "shopee.com.my",
    "shopee.ph",
    "shopee.tw",
    "shopee.co.th",
    "shopee.co.id"
]

# Cấu hình chuẩn theo Extension Shopee Cookie Multi-Country (TIGER 10 v3.2 / Shopee App 36448)
COUNTRY_INFO = {
    'shopee.vn': {'lang': 'vi'},
    'shopee.com.my': {'lang': 'en'},
    'shopee.ph': {'lang': 'en'},
    'shopee.tw': {'lang': 'zh-Hant'},
    'shopee.co.th': {'lang': 'th'},
    'shopee.sg': {'lang': 'en'},
    'shopee.co.id': {'lang': 'id'}
}
TIGER10_APP_VERSION = '36448'
TIGER10_RN_BUNDLE_VERSION = '6081003'
TIGER10_RN_VERSION = '1763129064'

def build_extension_suffix(domain="shopee.ph", has_language=False):
    """Xây dựng chuỗi suffix app signature chuẩn theo OSCAL TIGER 10 (Shopee App v3.64.48 / 36448)"""
    parts = []
    norm_dom = (domain or "shopee.ph").strip().lstrip('.').lower()
    if not has_language:
        lang = COUNTRY_INFO.get(norm_dom, {}).get('lang', 'en' if 'ph' in norm_dom else 'vi')
        parts.append(f"language={lang}")
    parts.append(f"SPC_RNBV={TIGER10_RN_BUNDLE_VERSION}")
    parts.append(f"shopee_app_version={TIGER10_APP_VERSION}")
    parts.append(f"shopee_rn_bundle_version={TIGER10_RN_BUNDLE_VERSION}")
    parts.append(f"shopee_rn_version={TIGER10_RN_VERSION}")
    return "; " + "; ".join(parts)

ADDITIONAL_COOKIES = build_extension_suffix("shopee.ph")

# Mobile User-Agent Presets (9 devices from extension v3.0)
import random
UA_PRESETS = {
    "iphone_ios18": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.6 Mobile/15E148 Safari/604.1",
    "iphone_ios17": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1",
    "iphone_ios16": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_7_10 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
    "ipad_ios17": "Mozilla/5.0 (iPad; CPU OS 17_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1",
    "android_s21": "Mozilla/5.0 (Linux; Android 14; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "android_s23": "Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36",
    "android_pixel8": "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36",
    "android_xiaomi": "Mozilla/5.0 (Linux; Android 13; 2201123G) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Mobile Safari/537.36",
    "android_oppo": "Mozilla/5.0 (Linux; Android 13; CPH2451) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36",
}

def random_ua_string():
    """Trả về UA string Mobile ngẫu nhiên từ 9 thiết bị preset"""
    return random.choice(list(UA_PRESETS.values()))

# Đường dẫn mặc định của Extension Shopee Cookie
import hashlib
EXTENSION_CANDIDATES = [
    r'E:\cookie_shopee_Tiger10',
    r'E:\reup SP mơi\Cookie Shopee 26.08.2026',
    r'E:\reup SP moi\Cookie Shopee 26.08.2026',
    r'E:\Extension shopee af'
]
EXTENSION_PATH = r'E:\cookie_shopee_Tiger10'
for _candidate in EXTENSION_CANDIDATES:
    if os.path.exists(_candidate):
        EXTENSION_PATH = _candidate
        break

def get_chromium_extension_id(path_str):
    """Tính toán Extension ID chuẩn Chromium cho unpacked extension từ đường dẫn"""
    raw_sha = hashlib.sha256(path_str.encode('utf-16le')).digest()[:16]
    return ''.join(chr(ord('a') + (b >> 4)) + chr(ord('a') + (b & 0x0F)) for b in raw_sha)

def install_extension_to_profile(profile_path, ext_path=EXTENSION_PATH):
    """
    Cài đặt và ghim Extension vào thư mục dữ liệu của 1 profile Gemlogin:
    1. Sao chép các tệp extension vào thư mục 'Default/Extensions/<ext_id>/<ver>_0/'
    2. Ghi cấu hình extension, embedded manifest & quyền hạn vào 'Secure Preferences' và 'Preferences' (location=1, state=1)
    3. Bật chế độ nhà phát triển (developer_mode=True) trong 'Preferences'
    4. Ghim extension lên thanh công cụ của Chrome trong 'Preferences'
    """
    if not os.path.exists(profile_path):
        return False, f"Thư mục profile không tồn tại: {profile_path}"
    
    ext_path = os.path.abspath(ext_path)
    default_dir = os.path.join(profile_path, 'Default')
    os.makedirs(default_dir, exist_ok=True)
    
    # Đọc manifest.json
    manifest_file = os.path.join(ext_path, 'manifest.json')
    if not os.path.exists(manifest_file):
        return False, f"Không tìm thấy file manifest.json tại: {ext_path}"
        
    try:
        with open(manifest_file, 'r', encoding='utf-8') as mf:
            manifest = json.load(mf)
    except Exception as e:
        return False, f"Lỗi đọc manifest.json: {e}"
        
    ext_id = get_chromium_extension_id(ext_path)
    manifest_ver = manifest.get('version', '3.0')
    ver_dir = f"{manifest_ver}_0"
    
    # 1. Sao chép tệp extension vào thư mục Default/Extensions/<ext_id>/<ver>_0/
    dest_ext_dir = os.path.join(default_dir, 'Extensions', ext_id, ver_dir)
    os.makedirs(dest_ext_dir, exist_ok=True)
    for item in os.listdir(ext_path):
        s = os.path.join(ext_path, item)
        d = os.path.join(dest_ext_dir, item)
        if os.path.isdir(s):
            if os.path.exists(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
            
    # 2. Tạo cấu hình extension
    scriptable_hosts = []
    for s in manifest.get('content_scripts', []):
        if s.get('matches'):
            scriptable_hosts.extend(s.get('matches'))
            
    ext_config = {
        'account_extension_type': 0,
        'ack_prompt_count': 1,
        'active_bit': True,
        'active_permissions': {
            'api': manifest.get('permissions', []),
            'explicit_host': manifest.get('host_permissions', []),
            'manifest_permissions': [],
            'scriptable_host': scriptable_hosts
        },
        'commands': {'_execute_action': {'was_assigned': True}},
        'content_settings': [],
        'creation_flags': 38,
        'disable_reasons': [],
        'first_install_time': '13424969468222703',
        'from_webstore': False,
        'granted_permissions': {
            'api': manifest.get('permissions', []),
            'explicit_host': manifest.get('host_permissions', []),
            'manifest_permissions': [],
            'scriptable_host': scriptable_hosts
        },
        'incognito_content_settings': [],
        'incognito_preferences': {},
        'last_update_time': '13424969468222703',
        'location': 1,
        'manifest': manifest,
        'newAllowFileAccess': True,
        'path': f"{ext_id}\\{ver_dir}",
        'preferences': {},
        'regular_only_preferences': {},
        'service_worker_registration_info': {'version': manifest_ver},
        'serviceworkerevents': [
            'runtime.onInstalled', 'runtime.onStartup', 'tabs.onUpdated', 'webRequest.onBeforeSendHeaders/s1'
        ],
        'state': 1,
        'was_installed_by_default': False,
        'was_installed_by_oem': False,
        'withholding_permissions': False
    }
    
    # 3. Cập nhật Secure Preferences
    sec_pref_path = os.path.join(default_dir, 'Secure Preferences')
    sec_data = {}
    if os.path.exists(sec_pref_path):
        try:
            with open(sec_pref_path, 'r', encoding='utf-8') as f:
                sec_data = json.load(f)
        except Exception:
            sec_data = {}
            
    if 'extensions' not in sec_data:
        sec_data['extensions'] = {}
    if 'settings' not in sec_data['extensions']:
        sec_data['extensions']['settings'] = {}
    sec_data['extensions']['settings'][ext_id] = ext_config
    
    with open(sec_pref_path, 'w', encoding='utf-8') as f:
        json.dump(sec_data, f, indent=2)
        
    # 4. Cập nhật Preferences (Ghim extension & bật developer mode)
    pref_path = os.path.join(default_dir, 'Preferences')
    pref_data = {}
    if os.path.exists(pref_path):
        try:
            with open(pref_path, 'r', encoding='utf-8') as f:
                pref_data = json.load(f)
        except Exception:
            pref_data = {}
            
    if 'extensions' not in pref_data:
        pref_data['extensions'] = {}
    if 'pinned_extensions' not in pref_data['extensions']:
        pref_data['extensions']['pinned_extensions'] = []
    if ext_id not in pref_data['extensions']['pinned_extensions']:
        pref_data['extensions']['pinned_extensions'].append(ext_id)
        
    if 'ui' not in pref_data['extensions']:
        pref_data['extensions']['ui'] = {}
    pref_data['extensions']['ui']['developer_mode'] = True
    
    if 'settings' not in pref_data['extensions']:
        pref_data['extensions']['settings'] = {}
    pref_data['extensions']['settings'][ext_id] = ext_config
        
    with open(pref_path, 'w', encoding='utf-8') as f:
        json.dump(pref_data, f, indent=2)
        
    return True, f"Đã cài đặt & ghim Extension [{ext_id}]"

import sqlite3
import shutil

def clear_shopee_site_data(profile_path, domain="shopee.ph", debug_addr=None):
    """
    Xoá cookie và toàn bộ dữ liệu trang web (Site Data: IndexedDB, Cache, LocalStorage) CHỈ cho trang shopee.ph (hoặc domain chỉ định):
    1. Xoá cookies trong SQLite Cookies database khớp với host_key LIKE '%shopee.ph%' (hoặc domain được chọn)
    2. Xoá dữ liệu IndexedDB của riêng domain đó
    3. Xoá CacheStorage / ServiceWorker của riêng domain đó
    4. Nếu trình duyệt đang chạy (debug_addr), gửi lệnh CDP Storage.clearDataForOrigin cho domain đó
    """
    if not os.path.exists(profile_path):
        return False, f"Thư mục profile không tồn tại: {profile_path}"
        
    target_domain = domain.strip() if domain else "shopee.ph"
    if target_domain == "shopee" or target_domain == "Tất cả (All)":
        target_domain = "shopee.ph"
        
    default_dir = os.path.join(profile_path, 'Default')
    cleaned_items = []
    
    # 1. Xoá Cookies từ SQLite DB CHỈ cho target_domain (ví dụ: shopee.ph)
    cookie_db = os.path.join(default_dir, 'Network', 'Cookies')
    if os.path.exists(cookie_db):
        try:
            conn = sqlite3.connect(cookie_db)
            cur = conn.cursor()
            query = f"DELETE FROM cookies WHERE host_key LIKE '%{target_domain}%'"
            cur.execute(query)
            deleted_cookies = cur.rowcount
            conn.commit()
            conn.close()
            if deleted_cookies > 0:
                cleaned_items.append(f"Xoá {deleted_cookies} cookies ({target_domain})")
        except Exception as e:
            cleaned_items.append(f"Lỗi cookies db: {e}")
            
    # 2. Xoá IndexedDB folders của riêng target_domain
    indexed_db_dir = os.path.join(default_dir, 'IndexedDB')
    if os.path.exists(indexed_db_dir):
        try:
            deleted_idb = 0
            for item in os.listdir(indexed_db_dir):
                if target_domain.lower() in item.lower():
                    item_path = os.path.join(indexed_db_dir, item)
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path, ignore_errors=True)
                        deleted_idb += 1
            if deleted_idb > 0:
                cleaned_items.append(f"Xoá {deleted_idb} IndexedDB ({target_domain})")
        except Exception as e:
            cleaned_items.append(f"Lỗi IndexedDB: {e}")
            
    # 3. Xoá Service Worker CacheStorage
    sw_dir = os.path.join(default_dir, 'Service Worker')
    if os.path.exists(sw_dir):
        try:
            cache_storage = os.path.join(sw_dir, 'CacheStorage')
            if os.path.exists(cache_storage):
                for item in os.listdir(cache_storage):
                    if target_domain.lower() in item.lower():
                        shutil.rmtree(os.path.join(cache_storage, item), ignore_errors=True)
        except Exception:
            pass

    # 4. Nếu trình duyệt đang mở (qua debug_addr), gửi lệnh CDP dọn dẹp riêng target_domain
    if debug_addr:
        try:
            req = urllib.request.Request(f"http://{debug_addr}/json")
            with urllib.request.urlopen(req, timeout=3) as r:
                tabs = json.loads(r.read().decode('utf-8'))
                pages = [t for t in tabs if t.get('type') == 'page']
                if pages:
                    ws_url = pages[0].get('webSocketDebuggerUrl')
                    ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=5)
                    ws.send(json.dumps({'id': 1, 'method': 'Network.enable'}))
                    ws.recv()
                    
                    origins = [
                        f"https://{target_domain}",
                        f"https://seller.{target_domain}",
                        f"https://affiliate.{target_domain}",
                        f"https://banhang.{target_domain}",
                    ]
                    for idx, orig in enumerate(origins, start=10):
                        ws.send(json.dumps({
                            'id': idx,
                            'method': 'Storage.clearDataForOrigin',
                            'params': {'origin': orig, 'storageTypes': 'all'}
                        }))
                        ws.recv()
                    ws.close()
                    cleaned_items.append(f"Dọn RAM CDP ({target_domain})")
        except Exception:
            pass

    msg = ", ".join(cleaned_items) if cleaned_items else f"Đã sạch dữ liệu {target_domain}"
    return True, msg

def suppress_chrome_restore_popups(profile_path):
    """
    Sửa file Preferences của Profile để xóa cờ Crash, ngăn chặn hoàn toàn thông báo 'Restore pages?'.
    """
    targets = [
        os.path.join(profile_path, "Preferences"),
        os.path.join(profile_path, "Default", "Preferences")
    ]
    for p in targets:
        if os.path.exists(p):
            try:
                with open(p, 'r', encoding='utf-8', errors='ignore') as f:
                    data = json.load(f)
                modified = False
                if 'profile' in data:
                    if data['profile'].get('exit_type') != 'Normal':
                        data['profile']['exit_type'] = 'Normal'
                        modified = True
                    if data['profile'].get('exited_cleanly') is not True:
                        data['profile']['exited_cleanly'] = True
                        modified = True
                if modified:
                    with open(p, 'w', encoding='utf-8') as f:
                        json.dump(data, f)
            except Exception:
                pass

def open_profile_with_extension(profile_path, browser_version=140, ext_path=EXTENSION_PATH, clear_site_data=False, domain="shopee.ph", no_proxy=True, proxy=None):
    """
    Mở trực tiếp profile Gemlogin bằng chrome.exe kèm cờ --load-extension
    để nạp Extension Cookie Shopee ngay lập tức lên thanh công cụ.
    Tùy chọn clear_site_data=True sẽ dọn sạch cookies & site data trước khi mở.
    no_proxy=True: Dùng cờ --no-proxy-server để dùng IP mạng chính trực tiếp, không fake IP.
    """
    if clear_site_data:
        clear_shopee_site_data(profile_path, domain=domain)

    suppress_chrome_restore_popups(profile_path)
    ext_path = os.path.abspath(ext_path)
    
    # Tìm file thực thi chrome.exe của Gemlogin
    candidates = [
        rf"C:\Users\{os.getlogin()}\.gemlogin\browser\{browser_version}\Chrome-bin\chrome.exe",
        rf"C:\Users\{os.getlogin()}\.gemlogin\browser\140\Chrome-bin\chrome.exe",
        rf"C:\Users\{os.getlogin()}\.gemlogin\browser\141\Chrome-bin\chrome.exe",
    ]
    
    chrome_exe = None
    for c in candidates:
        if os.path.exists(c):
            chrome_exe = c
            break
            
    if not chrome_exe:
        return False, "Không tìm thấy chrome.exe của Gemlogin"
        
    cmd = [
        chrome_exe,
        f"--user-data-dir={profile_path}",
        f"--load-extension={ext_path}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
        "--disable-infobars",
        "--disable-notifications",
        "--noerrdialogs",
        "--disable-features=Translate,OptimizationHints,MediaRouter"
    ]
    
    if no_proxy:
        cmd.extend(["--no-proxy-server", "--proxy-bypass-list=*"])
    elif proxy:
        p_str = proxy.strip()
        if p_str.startswith("http://") or p_str.startswith("socks5://"):
            parts = p_str.split("://", 1)
            scheme = parts[0]
            host_port = parts[1].split(":")
            if len(host_port) >= 2:
                cmd.append(f"--proxy-server={scheme}://{host_port[0]}:{host_port[1]}")
        else:
            host_port = p_str.split(":")
            if len(host_port) >= 2:
                cmd.append(f"--proxy-server={host_port[0]}:{host_port[1]}")

    cmd.append(f"https://{domain}")
    
    try:
        subprocess.Popen(cmd)
        mode_str = " (Dùng IP mạng chính)" if no_proxy else (" (Proxy: " + (proxy or "mặc định") + ")")
        return True, f"Đã mở profile kèm extension{mode_str}"
    except Exception as e:
        return False, f"Lỗi khởi động trình duyệt: {e}"

def open_profile_with_extension_and_cdp(profile_path, port=52000, ext_path=EXTENSION_PATH, initial_url=None, no_proxy=True, proxy=None):
    """
    Khởi chạy Chrome trực tiếp kèm Extension và mở cổng Remote Debugging (CDP).
    Đảm bảo 100% Extension hoạt động và tự động ép giao diện sang Mobile.
    Nếu no_proxy=True: Dùng cờ --no-proxy-server và --proxy-bypass-list=* để kết nối trực tiếp qua mạng chính.
    Trả về (proc, debug_addr) hoặc (None, None).
    """
    suppress_chrome_restore_popups(profile_path)
    ext_path = os.path.abspath(ext_path)
    
    chrome_exe = None
    browser_base = rf"C:\Users\{os.getlogin()}\.gemlogin\browser"
    if os.path.exists(browser_base):
        ver_dirs = sorted([d for d in os.listdir(browser_base) if os.path.isdir(os.path.join(browser_base, d))],
                          key=lambda x: int(x) if x.isdigit() else 0, reverse=True)
        for vd in ver_dirs:
            p = os.path.join(browser_base, vd, "Chrome-bin", "chrome.exe")
            if os.path.exists(p):
                chrome_exe = p
                break
            
    if not chrome_exe:
        return None, None
        
    cmd = [
        chrome_exe,
        f"--user-data-dir={profile_path}",
        f"--load-extension={ext_path}",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-session-crashed-bubble",
        "--hide-crash-restore-bubble",
        "--disable-infobars",
        "--disable-notifications",
        "--noerrdialogs",
        "--disable-features=Translate,OptimizationHints,MediaRouter"
    ]
    
    if no_proxy:
        cmd.extend(["--no-proxy-server", "--proxy-bypass-list=*"])
    elif proxy:
        p_str = proxy.strip()
        if p_str.startswith("http://") or p_str.startswith("socks5://"):
            parts = p_str.split("://", 1)
            scheme = parts[0]
            host_port = parts[1].split(":")
            if len(host_port) >= 2:
                cmd.append(f"--proxy-server={scheme}://{host_port[0]}:{host_port[1]}")
        else:
            host_port = p_str.split(":")
            if len(host_port) >= 2:
                cmd.append(f"--proxy-server={host_port[0]}:{host_port[1]}")

    if initial_url:
        cmd.append(initial_url)
        
    try:
        proc = subprocess.Popen(cmd)
        return proc, f"127.0.0.1:{port}"
    except Exception as e:
        print(f"Error launching chrome with ext & cdp: {e}")
        return None, None

def get_running_profiles():
    """
    Detects which profiles are already running on the system
    by scanning chrome.exe command lines.
    Returns a set of running profile IDs.
    """
    running_ids = set()
    try:
        # Run PowerShell command to get chrome.exe command lines
        cmd = 'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \\"name=\'chrome.exe\'\\" | Select-Object CommandLine | ConvertTo-Json"'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding='utf-8')
        
        stdout = result.stdout.strip()
        if not stdout:
            return running_ids
            
        data = json.loads(stdout)
        if isinstance(data, dict):
            data = [data]
            
        for item in data:
            cmdline = item.get('CommandLine') or ''
            # Matches F:\gemlogin\profiles\1 or similar path format
            match = re.search(r'--user-data-dir=["\']?.*profiles[\\/](\d+)["\']?', cmdline)
            if match:
                running_ids.add(int(match.group(1)))
    except Exception as e:
        print(f"Warning: Could not detect running profiles via PowerShell: {e}")
        print("Falling back to assuming all profiles started by this script should be closed.")
    return running_ids

def api_get_profiles(retries=3, delay=1.5, logger_callback=None):
    """
    Fetches ALL profiles from Gemlogin local API with pagination and automatic retries.
    """
    def _log(msg):
        if logger_callback:
            logger_callback(msg)
        else:
            print(msg)

    for attempt in range(1, retries + 1):
        all_profiles = []
        seen_ids = set()

        # Cách 1: Gọi trực tiếp /api/profiles với phân trang (Gemlogin trả về profiles của tất cả groups)
        try:
            page = 1
            while True:
                url = f"{GEMLOGIN_API}/api/profiles?per_page=500&page={page}"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as response:
                    res = json.loads(response.read().decode('utf-8'))
                    if not res.get('success'):
                        break
                    data = res.get('data', [])
                    if not data:
                        break
                    for p in data:
                        pid = p.get('id')
                        if pid not in seen_ids:
                            seen_ids.add(pid)
                            all_profiles.append(p)
                    if len(data) < 500:
                        break
                    page += 1
        except Exception as e:
            if attempt < retries:
                _log(f"⏳ Đang kết nối lại Gemlogin API (lần {attempt}/{retries})...")

        if all_profiles:
            return all_profiles

        # Cách 2: Nếu cách 1 chưa có dữ liệu, thử quét theo từng group (dự phòng)
        try:
            group_ids = [None]
            req = urllib.request.Request(f"{GEMLOGIN_API}/api/groups", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as response:
                res = json.loads(response.read().decode('utf-8'))
                if res.get('success'):
                    for g in res.get('data', []):
                        group_ids.append(g['id'])
            
            for gid in group_ids:
                page = 1
                while True:
                    url = f"{GEMLOGIN_API}/api/profiles?per_page=500&page={page}"
                    if gid is not None:
                        url += f"&group_id={gid}"
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=10) as response:
                        res = json.loads(response.read().decode('utf-8'))
                        if not res.get('success'):
                            break
                        data = res.get('data', [])
                        if not data:
                            break
                        for p in data:
                            pid = p.get('id')
                            if pid not in seen_ids:
                                seen_ids.add(pid)
                                all_profiles.append(p)
                        if len(data) < 500:
                            break
                        page += 1
        except Exception:
            pass

        if all_profiles:
            return all_profiles

        if attempt < retries:
            time.sleep(delay)

    if not all_profiles:
        _log(f"⚠️ Không tìm thấy profile nào từ Gemlogin API tại {GEMLOGIN_API}")
    return all_profiles

def api_start_profile(profile_id):
    """
    Starts a profile via Gemlogin API.
    Returns (remote_debugging_address, driver_path) on success, or None.
    """
    url = f"{GEMLOGIN_API}/api/profiles/start/{profile_id}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=15) as response:
            res = json.loads(response.read().decode('utf-8'))
            if res.get('success') and 'data' in res:
                return res['data'].get('remote_debugging_address'), res['data'].get('driver_path')
    except Exception as e:
        print(f"Error starting profile {profile_id}: {e}")
    return None, None

def api_close_profile(profile_id):
    """
    Closes a profile via Gemlogin API
    """
    url = f"{GEMLOGIN_API}/api/profiles/close/{profile_id}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=10) as response:
            res = json.loads(response.read().decode('utf-8'))
            return res.get('success', False)
    except Exception as e:
        print(f"Error closing profile {profile_id}: {e}")
    return False

def force_close_profile_browser(p_id, debug_addr=None, proc=None, profile_path=None):
    """
    Đóng sạch sẽ hoàn toàn 100% cửa sổ trình duyệt Chrome của profile Gemlogin:
    1. Gửi lệnh CDP Browser.close tới cổng Debugging Browser (/json/version)
    2. Nếu proc (Popen) còn sống, gọi proc.kill()
    3. Gọi API Gemlogin api_close_profile(p_id)
    4. Dùng psutil diệt triệt để bất kỳ tiến trình chrome.exe nào thuộc về profile này
    """
    # 1. CDP Browser.close qua webSocketDebuggerUrl
    if debug_addr:
        try:
            url = f"http://{debug_addr}/json/version"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=2) as resp:
                v_data = json.loads(resp.read().decode('utf-8'))
                b_ws = v_data.get('webSocketDebuggerUrl')
                if b_ws:
                    ws_b = websocket.create_connection(b_ws, suppress_origin=True, timeout=2)
                    ws_b.send(json.dumps({'id': 999, 'method': 'Browser.close'}))
                    try:
                        ws_b.recv()
                    except Exception:
                        pass
                    ws_b.close()
        except Exception:
            pass

    # 2. Xử lý Popen object nếu có
    if proc:
        try:
            proc.wait(timeout=1.0)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    # 3. Đồng bộ trạng thái với Gemlogin API
    try:
        api_close_profile(p_id)
    except Exception:
        pass

    # 4. Sử dụng psutil đảm bảo không có bất kỳ chrome.exe nào của profile này còn chạy ngầm
    try:
        import psutil
        needle = f"profiles\\{p_id}".lower()
        needle_slash = f"profiles/{p_id}".lower()
        p_path_norm = os.path.normpath(profile_path).lower() if profile_path else ""

        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if p.info['name'] and p.info['name'].lower() == 'chrome.exe':
                    cmdline = ' '.join(p.info['cmdline'] or []).lower()
                    if needle in cmdline or needle_slash in cmdline or (p_path_norm and p_path_norm in cmdline):
                        p.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except Exception:
        pass

def get_websocket_url(debug_addr):
    """
    Queries /json to get the active target list and webSocketDebuggerUrl
    Ưu tiên chọn tab đang mở Shopee.
    """
    url = f"http://{debug_addr}/json"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=3) as response:
                targets = json.loads(response.read().decode('utf-8'))
                # Ưu tiên target có URL chứa shopee
                for target in targets:
                    if target.get('type') == 'page' and 'shopee' in (target.get('url') or '').lower():
                        return target.get('webSocketDebuggerUrl')
                # Nếu không có shopee, chọn bất kỳ target type == 'page'
                for target in targets:
                    if target.get('type') == 'page':
                        return target.get('webSocketDebuggerUrl')
        except Exception:
            time.sleep(1)
    return None

def override_navigator_via_cdp(ws_url, ua_string):
    """
    Giả lập Mobile UA 2 lớp qua CDP (tương đương extension v3.0):
    Lớp 1: Network.setUserAgentOverride (HTTP Header)
    Lớp 2: Runtime.evaluate ghi đè navigator.* (JS context)
    """
    try:
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
        
        # Lớp 1: Ghi đè HTTP Header User-Agent
        is_apple = 'iPhone' in ua_string or 'iPad' in ua_string
        platform = 'iPhone' if 'iPhone' in ua_string else ('iPad' if 'iPad' in ua_string else 'Linux armv8l')
        
        ws.send(json.dumps({
            "id": 20,
            "method": "Network.setUserAgentOverride",
            "params": {
                "userAgent": ua_string,
                "platform": platform
            }
        }))
        ws.recv()
        
        # Lớp 2: Ghi đè navigator.* trong JavaScript context (giống inject.js overrideNavigator)
        vendor = "Apple Computer, Inc." if is_apple else "Google Inc."
        app_version = ua_string.replace("Mozilla/", "")
        
        js_override = """
        (function() {
            var defineProp = function(propName, propValue) {
                try {
                    Object.defineProperty(navigator, propName, {
                        get: function() { return propValue; },
                        configurable: true
                    });
                } catch(e) {}
            };
            defineProp('userAgent', %s);
            defineProp('appVersion', %s);
            defineProp('platform', %s);
            defineProp('maxTouchPoints', 5);
            defineProp('vendor', %s);
        })();
        """ % (json.dumps(ua_string), json.dumps(app_version), json.dumps(platform), json.dumps(vendor))
        
        ws.send(json.dumps({
            "id": 21,
            "method": "Runtime.evaluate",
            "params": {"expression": js_override}
        }))
        ws.recv()
        
        ws.close()
        return True
    except Exception as e:
        print(f"    ⚠️ Mobile UA override error: {e}")
        return False

def extract_csrf_5_steps(ws_url, shopee_domain):
    """
    Trích xuất CSRF Token theo pipeline 5 bước (giống extension v3.0 inject.js):
    1. document.cookie regex csrftoken
    2. meta[name="csrf-token"]
    3. input[name="csrfmiddlewaretoken"]
    4. window.csrftoken / window.csrf_token
    5. fetch API ngầm /api/v4/homepage/campaign_modules (buộc Shopee cấp csrftoken mới)
    Trả về csrf_token string hoặc None
    """
    csrf_token = None
    
    try:
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
        
        # Bước 1-4: Trích xuất CSRF từ nhiều nguồn trong DOM (giống extractCsrfData())
        js_extract = """
        (function() {
            var csrfFromCookie = '';
            var match = document.cookie.match(/csrftoken=([^;]+)/);
            if (match) csrfFromCookie = match[1];
            
            var metaTag = document.querySelector('meta[name="csrf-token"]');
            var csrfFromMeta = metaTag ? metaTag.getAttribute('content') : '';
            
            var inputTag = document.querySelector('input[name="csrfmiddlewaretoken"]');
            var csrfFromInput = inputTag ? inputTag.value : '';
            
            var csrfFromWindow = window.csrftoken || window.csrf_token || '';
            
            return csrfFromCookie || csrfFromMeta || csrfFromInput || csrfFromWindow || '';
        })()
        """
        
        ws.send(json.dumps({
            "id": 30,
            "method": "Runtime.evaluate",
            "params": {"expression": js_extract, "returnByValue": True}
        }))
        res = json.loads(ws.recv())
        csrf_token = res.get('result', {}).get('result', {}).get('value', '')
        
        if csrf_token:
            ws.close()
            return csrf_token
        
        # Bước 5: Gọi API ngầm buộc Shopee cấp csrftoken mới (giống fetchWithCreds())
        js_fetch = """
        (async function() {
            try {
                await fetch('https://%s/api/v4/homepage/campaign_modules', {
                    method: 'GET', 
                    credentials: 'include'
                });
                // Đợi 1 giây cho cookie được set
                await new Promise(r => setTimeout(r, 1000));
                var match = document.cookie.match(/csrftoken=([^;]+)/);
                return match ? match[1] : '';
            } catch(e) {
                return '';
            }
        })()
        """ % shopee_domain
        
        ws.send(json.dumps({
            "id": 31,
            "method": "Runtime.evaluate",
            "params": {"expression": js_fetch, "returnByValue": True, "awaitPromise": True}
        }))
        res2 = json.loads(ws.recv())
        csrf_token = res2.get('result', {}).get('result', {}).get('value', '')
        
        ws.close()
    except Exception as e:
        print(f"    ⚠️ CSRF 5-step pipeline error: {e}")
    
def wait_for_login_page_loaded(ws_url, timeout=18):
    """
    Chờ trang Shopee tải xong DOM và hiển thị các trường đăng nhập hoặc nút đăng nhập.
    Tránh tình trạng trang đang trắng / Loading mà đã vội vàng thao tác script.
    Trả về (True, 'Đã tải xong') hoặc (False, 'Lý do timeout/lỗi').
    """
    start_time = time.time()
    
    check_js = """
    (() => {
        const readyState = document.readyState;
        const allInputs = Array.from(document.querySelectorAll('input'));
        
        // Kiểm tra xem có ô nhập username / password hiển thị không
        const hasUserInput = Boolean(
            document.querySelector('input[name="loginKey"]') ||
            document.querySelector('input[autocomplete="username"]') ||
            allInputs.some(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null)
        );
        const hasPassInput = Boolean(
            document.querySelector('input[name="password"]') ||
            document.querySelector('input[autocomplete="current-password"]') ||
            allInputs.some(i => i.type === 'password' && i.offsetParent !== null)
        );
        const hasLoginBtn = Boolean(
            document.querySelector('button[type="submit"]') ||
            Array.from(document.querySelectorAll('button, div[role="button"]')).some(b => {
                const t = (b.innerText || b.textContent || '').trim().toLowerCase();
                return t === 'log in' || t === 'login' || t === 'đăng nhập' || t.includes('facebook');
            })
        );
        
        return {
            readyState: readyState,
            formReady: (hasUserInput && hasPassInput) || (hasUserInput && hasLoginBtn),
            hasUserInput: hasUserInput,
            hasPassInput: hasPassInput,
            hasLoginBtn: hasLoginBtn
        };
    })()
    """
    
    while time.time() - start_time < timeout:
        try:
            ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=3)
            ws.send(json.dumps({'id': 201, 'method': 'Runtime.evaluate', 'params': {'expression': check_js, 'returnByValue': True}}))
            res_raw = ws.recv()
            ws.close()
            res = json.loads(res_raw).get('result', {}).get('result', {}).get('value', {})
            if res and res.get('formReady'):
                return True, "Trang đăng nhập đã tải hoàn tất form nhập liệu"
        except Exception:
            pass
        time.sleep(1.0)
        
    return False, "Trang tải quá lâu hoặc chưa hiển thị form đăng nhập (trang trắng/mạng chậm)"

def perform_auto_facebook_login(ws_url, domain="shopee.ph", debug_addr=None):
    """
    Tự động đợi trang Shopee tải hoàn chỉnh, dùng tín hiệu Trusted CDP Mouse Click bấm nút Facebook và nút Continue.
    """
    target_domain = domain if domain else "shopee.ph"
    
    try:
        # Chờ trang tải hoàn tất form/nút đăng nhập
        wait_for_login_page_loaded(ws_url, timeout=12)
        
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=20)
        
        # 1. Tìm tọa độ nút 'Login with Facebook'
        get_fb_coords_js = """
        (() => {
            for (const el of document.querySelectorAll('button, a, div[role="button"], div')) {
                if (el.closest('footer') || el.closest('.footer')) continue;
                const t = (el.innerText || '').trim().toLowerCase();
                if (t === 'facebook' || t === 'login with facebook') {
                    el.scrollIntoView({block: 'center'});
                    const rect = el.getBoundingClientRect();
                    return {
                        success: true,
                        x: Math.round(rect.left + rect.width / 2),
                        y: Math.round(rect.top + rect.height / 2)
                    };
                }
            }
            return {success: false};
        })()
        """
        
        fb_coords = None
        for sec in range(1, 16):
            ws.send(json.dumps({'id': 110 + sec, 'method': 'Runtime.evaluate', 'params': {'expression': get_fb_coords_js, 'returnByValue': True}}))
            res_fb = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', {})
            if res_fb.get('success'):
                fb_coords = res_fb
                break
            time.sleep(1)
            
        if not fb_coords:
            ws.close()
            return False, "Không tìm thấy nút Facebook trên trang"
            
        # 3. Gửi Trusted Mouse Click vào nút Facebook
        x, y = fb_coords['x'], fb_coords['y']
        ws.send(json.dumps({'id': 130, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseMoved', 'x': x, 'y': y}}))
        ws.recv()
        ws.send(json.dumps({'id': 131, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1}}))
        ws.recv()
        time.sleep(0.08)
        ws.send(json.dumps({'id': 132, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1}}))
        ws.recv()
        
        # 4. Đợi cửa sổ Facebook OAuth mở ra (5 giây)
        time.sleep(5)
        
        ws_fb = ws
        fb_tab = None
        if debug_addr:
            try:
                req_t = urllib.request.Request(f"http://{debug_addr}/json")
                with urllib.request.urlopen(req_t, timeout=4) as rt:
                    tabs = json.loads(rt.read().decode('utf-8'))
                for t in tabs:
                    if 'facebook.com' in t.get('url', '').lower():
                        fb_tab = t
                        break
                if fb_tab and fb_tab.get('webSocketDebuggerUrl') != ws_url:
                    ws_fb = websocket.create_connection(fb_tab.get('webSocketDebuggerUrl'), suppress_origin=True, timeout=10)
            except Exception:
                pass
                
        # 5. Tìm tọa độ nút 'Continue' trên Facebook
        get_cont_coords_js = """
        (() => {
            for (const el of document.querySelectorAll('button, div[role="button"], a, input[type="submit"], span, div')) {
                const t = (el.innerText || el.textContent || el.value || '').trim().toLowerCase();
                if (t === 'continue' || t.startsWith('continue as') || t.includes('tiếp tục') || t.includes('dưới tên')) {
                    el.scrollIntoView({block: 'center'});
                    const rect = el.getBoundingClientRect();
                    return {
                        success: true,
                        x: Math.round(rect.left + rect.width / 2),
                        y: Math.round(rect.top + rect.height / 2)
                    };
                }
            }
            const confirmBtn = document.querySelector('[name="__CONFIRM__"], button[name="__CONFIRM__"]');
            if (confirmBtn) {
                confirmBtn.scrollIntoView({block: 'center'});
                const rect = confirmBtn.getBoundingClientRect();
                return {
                    success: true,
                    x: Math.round(rect.left + rect.width / 2),
                    y: Math.round(rect.top + rect.height / 2)
                };
            }
            return {success: false};
        })()
        """
        
        cont_coords = None
        for sec in range(1, 16):
            ws_fb.send(json.dumps({'id': 140 + sec, 'method': 'Runtime.evaluate', 'params': {'expression': get_cont_coords_js, 'returnByValue': True}}))
            res_cont = json.loads(ws_fb.recv()).get('result', {}).get('result', {}).get('value', {})
            if res_cont.get('success'):
                cont_coords = res_cont
                break
            time.sleep(1)
            
        if cont_coords:
            cx, cy = cont_coords['x'], cont_coords['y']
            ws_fb.send(json.dumps({'id': 160, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseMoved', 'x': cx, 'y': cy}}))
            ws_fb.recv()
            ws_fb.send(json.dumps({'id': 161, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mousePressed', 'x': cx, 'y': cy, 'button': 'left', 'clickCount': 1}}))
            ws_fb.recv()
            time.sleep(0.08)
            ws_fb.send(json.dumps({'id': 162, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseReleased', 'x': cx, 'y': cy, 'button': 'left', 'clickCount': 1}}))
            ws_fb.recv()
        else:
            # Fallback
            ws_fb.send(json.dumps({'id': 163, 'method': 'Runtime.evaluate', 'params': {'expression': 'var b = document.querySelector("[name=\'__CONFIRM__\']"); if(b) b.click();'}}))
            try: ws_fb.recv()
            except Exception: pass
            
        if ws_fb != ws:
            try: ws_fb.close()
            except Exception: pass
            
        # 6. Đợi Shopee nhận phiên đăng nhập và chuyển hướng (6-8 giây)
        time.sleep(6)
        ws.close()
        return True, "Đã tự động bấm Login with Facebook và Continue thành công"
    except Exception as e:
        return False, f"Lỗi tự động Login FB: {e}"

def parse_google_sheet_url_to_csv_url(sheet_url):
    import re
    sheet_url = (sheet_url or '').strip()
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', sheet_url)
    if not m:
        return sheet_url
    sheet_id = m.group(1)
    gid_m = re.search(r'[#&?]gid=([0-9]+)', sheet_url)
    gid = gid_m.group(1) if gid_m else "0"
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"

def col_letter_to_index(col):
    if isinstance(col, int):
        return col
    col = str(col).strip().upper()
    if not col:
        return -1
    idx = 0
    for ch in col:
        if 'A' <= ch <= 'Z':
            idx = idx * 26 + (ord(ch) - ord('A') + 1)
        else:
            return -1
    return idx - 1

DEFAULT_SHOPEE_PASSWORDS = ("Khoa01@c", "Khoa01@@c")

def get_password_candidates(configured_pass="Khoa01@c"):
    """
    Trả về danh sách mật khẩu thử lần lượt khi đăng nhập Shopee.
    Luôn bao gồm 2 mật khẩu mặc định: 'Khoa01@c' và 'Khoa01@@c' (không trùng lặp).
    """
    candidates = []
    if configured_pass:
        for part in re.split(r'[|,\n;]+', str(configured_pass)):
            pw = part.strip()
            if pw and pw not in candidates:
                candidates.append(pw)
    for pw in DEFAULT_SHOPEE_PASSWORDS:
        if pw not in candidates:
            candidates.append(pw)
    return candidates

def resolve_user_col_for_domain(domain, fallback_col="F"):
    """
    Xác định cột Username chuẩn trên Google Sheet theo quốc gia Shopee:
    - shopee.ph -> Cột F
    - shopee.com.my -> Cột I
    - Các thị trường khác -> Dùng cột người dùng cấu hình (fallback_col)
    """
    norm = (domain or "").strip().lstrip('.').lower()
    if norm == "shopee.ph":
        return "F"
    if norm == "shopee.com.my":
        return "I"
    col = (fallback_col or "F").strip().upper()
    return col if col else "F"

def fetch_accounts_from_google_sheet(sheet_url, user_col="F", profile_col="E"):
    """
    Tải danh sách tài khoản từ Google Sheet theo đúng cột cấu hình.
    user_col: Cột chứa Username Shopee (F cho Shopee PH, I cho Shopee MY)
    profile_col: Cột chứa Tên Profile Gemlogin (mặc định E)
    Trả về (account_map {profile_name_upper: username}, message).
    """
    csv_url = parse_google_sheet_url_to_csv_url(sheet_url)
    account_map = {}
    if not csv_url:
        return account_map, "Link Google Sheet không hợp lệ"
        
    u_idx = col_letter_to_index(user_col)
    p_idx = col_letter_to_index(profile_col)
    if u_idx < 0: u_idx = 5  # Default F
    if p_idx < 0: p_idx = 4  # Default E
    max_idx = max(u_idx, p_idx)
    
    header_tokens = {'ph', 'my', 'id', 'vn', 'th', 'tw', 'sg', 'username', 'user', 'tk shopee'}
    
    try:
        req = urllib.request.Request(
            csv_url, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            content = response.read().decode('utf-8', errors='ignore')
            
        import io
        reader = csv.reader(io.StringIO(content))
        for row in reader:
            if len(row) > max_idx:
                username = row[u_idx].strip()
                p_name = row[p_idx].strip().upper()
                if (username and p_name and ' ' not in username
                        and username.lower() not in header_tokens
                        and not p_name.startswith('TÊN')
                        and not username.lower().startswith('user')
                        and not username.lower().startswith('id ')):
                    account_map[p_name] = username
                    
        return account_map, f"Đã nạp {len(account_map)} tài khoản từ Google Sheet (Cột {str(user_col).upper()}: User, Cột {str(profile_col).upper()}: Profile)."
    except Exception as e:
        return account_map, f"Lỗi tải Google Sheet: {e}"

def lookup_username_for_profile(account_map, profile_name):
    """
    Tra cứu Username Shopee từ account_map theo tên profile Gemlogin.
    Hỗ trợ khớp chính xác và khớp thông minh khi tên profile trên Gemlogin
    được đánh số dạng PH4010..PH4099, PH40100 trong khi trên Google Sheet
    kéo công thức thành PH410..PH499, PH500.
    """
    if not account_map or not profile_name:
        return ""
    k = str(profile_name).strip().upper()
    if k in account_map:
        return account_map[k]
    m = re.match(r'^([A-Z]+)(\d)0(\d{1,3})$', k)
    if m:
        prefix, series_digit, tail = m.group(1), int(m.group(2)), int(m.group(3))
        alt_num = series_digit * 100 + tail
        alt_key = f"{prefix}{alt_num}"
        if alt_key in account_map:
            return account_map[alt_key]
    return ""

def find_google_credentials_file():
    """
    Tự động tìm file Google Service Account JSON hợp lệ trên máy (không bao giờ đẩy lên git).
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base_dir, "credentials.json"),
        os.path.join(base_dir, "service_account.json"),
        r"E:\0 - Post SP phone\credentials.json",
        r"E:\0 - duet phone\credentials\service_account.json",
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("type") == "service_account" and data.get("private_key"):
                    return path
            except Exception:
                pass
    return None

def parse_google_sheet_id_and_gid(sheet_url):
    sheet_url = (sheet_url or "").strip()
    m = re.search(r'/spreadsheets/d/([a-zA-Z0-9-_]+)', sheet_url)
    if not m:
        return None, None
    sheet_id = m.group(1)
    gid_m = re.search(r'[#&?]gid=([0-9]+)', sheet_url)
    gid = int(gid_m.group(1)) if gid_m else None
    return sheet_id, gid

class GoogleSheetReporter:
    """
    Ghi trạng thái lỗi lấy cookie trực tiếp vào cột C của Google Sheet theo đúng dòng profile (cột E).
    Khởi tạo 1 lần cho mỗi đợt chạy để cache ánh xạ tên profile -> số dòng và tránh gọi thừa API.
    """
    def __init__(self, sheet_url, profile_col="E", status_col="C", creds_path=None):
        import threading
        self.sheet_url = (sheet_url or "").strip()
        self.profile_col = (profile_col or "E").strip().upper()
        self.status_col = (status_col or "C").strip().upper()
        self.creds_path = creds_path or find_google_credentials_file()
        self._lock = threading.Lock()
        self._ws = None
        self._row_map = {}
        self._init_done = False
        self._init_error = None

    def _ensure_connected(self):
        if self._init_done:
            return self._ws is not None
        self._init_done = True
        if not self.sheet_url:
            self._init_error = "Chưa có Link Google Sheet"
            return False
        if not self.creds_path:
            self._init_error = "Không tìm thấy file credentials.json (Service Account)"
            return False
        sheet_id, gid = parse_google_sheet_id_and_gid(self.sheet_url)
        if not sheet_id:
            self._init_error = "Link Google Sheet không hợp lệ"
            return False
        try:
            import gspread
            from google.oauth2.service_account import Credentials
            creds = Credentials.from_service_account_file(
                self.creds_path,
                scopes=["https://www.googleapis.com/auth/spreadsheets"]
            )
            gc = gspread.authorize(creds)
            sh = gc.open_by_key(sheet_id)
            ws = sh.get_worksheet_by_id(gid) if gid is not None else sh.sheet1
            if ws is None:
                ws = sh.sheet1
            p_col_idx = col_letter_to_index(self.profile_col) + 1
            if p_col_idx <= 0:
                p_col_idx = 5  # Cột E
            col_vals = ws.col_values(p_col_idx)
            row_map = {}
            for row_idx, raw_name in enumerate(col_vals, start=1):
                key = (raw_name or "").strip().upper()
                if key:
                    row_map[key] = row_idx
            self._ws = ws
            self._row_map = row_map
            return True
        except Exception as e:
            self._init_error = f"Lỗi kết nối Google Sheet API: {e}"
            return False

    def _find_row_number(self, profile_name):
        if not self._row_map or not profile_name:
            return None
        k = str(profile_name).strip().upper()
        if k in self._row_map:
            return self._row_map[k]
        m = re.match(r'^([A-Z]+)(\d)0(\d{1,3})$', k)
        if m:
            prefix, series_digit, tail = m.group(1), int(m.group(2)), int(m.group(3))
            alt_key = f"{prefix}{series_digit * 100 + tail}"
            if alt_key in self._row_map:
                return self._row_map[alt_key]
        return None

    def write_error(self, profile_name, error_text, domain=None):
        """
        Ghi nội dung lỗi vào cột C (hoặc self.status_col) đúng dòng của profile trên Google Sheet.
        Trả về (ok: bool, message: str).
        """
        if not error_text:
            return False, "Không có nội dung lỗi"
        with self._lock:
            if not self._ensure_connected():
                return False, self._init_error or "Chưa kết nối được Google Sheet"
            row_num = self._find_row_number(profile_name)
            if not row_num:
                return False, f"Không tìm thấy dòng của '{profile_name}' ở cột {self.profile_col}"
            s_col_idx = col_letter_to_index(self.status_col) + 1
            if s_col_idx <= 0:
                s_col_idx = 3  # Cột C
            qg = get_country_code(domain).upper() if domain else ""
            val = f"{error_text} ({qg})" if (qg and f"({qg})" not in error_text) else str(error_text)
            try:
                self._ws.update_cell(row_num, s_col_idx, val)
                return True, f"Đã ghi lỗi '{val}' vào ô {self.status_col}{row_num} trên Google Sheet"
            except Exception as e:
                return False, f"Lỗi ghi vào ô {self.status_col}{row_num}: {e}"

def perform_auto_form_login(ws_url, domain="shopee.ph", username="", password="Khoa01@c"):
    """
    Tự động điền Username & Mật khẩu vào form đăng nhập Shopee, đợi React cập nhật state rồi click nút LOG IN.
    """
    try:
        # Chờ trang tải hoàn tất form nhập liệu (tối đa 15 giây)
        form_ok, form_msg = wait_for_login_page_loaded(ws_url, timeout=15)
        if not form_ok:
            return False, f"Trang chưa sẵn sàng điền form ({form_msg})"

        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=20)
        
        # 1. Điền Username và Password vào Form (kích hoạt đầy đủ sự kiện cho React)
        fill_form_js = """
        ((user, pass) => {
            function setInput(input, value) {
                if (!input) return false;
                input.focus();
                const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                if (setter) {
                    setter.call(input, value);
                } else {
                    input.value = value;
                }
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
                input.dispatchEvent(new Event('blur', { bubbles: true }));
                return true;
            }
            
            const allInputs = Array.from(document.querySelectorAll('input'));
            const userInput = document.querySelector('input[name="loginKey"]')
                || document.querySelector('input[autocomplete="username"]')
                || allInputs.find(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null)
                || document.querySelector('input[type="text"]');
            const passInput = document.querySelector('input[name="password"]')
                || document.querySelector('input[autocomplete="current-password"]')
                || allInputs.find(i => i.type === 'password' && i.offsetParent !== null)
                || document.querySelector('input[type="password"]');
            
            const userFilled = setInput(userInput, user);
            const passFilled = setInput(passInput, pass);
            
            return {
                success: userFilled && passFilled,
                userFilled: userFilled,
                passFilled: passFilled
            };
        })(%s, %s)
        """ % (json.dumps(username), json.dumps(password))
        
        ws.send(json.dumps({'id': 302, 'method': 'Runtime.evaluate', 'params': {'expression': fill_form_js, 'returnByValue': True}}))
        fill_res = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', {})
        
        if not fill_res or not fill_res.get('userFilled'):
            ws.close()
            return False, "Không tìm thấy ô điền tên đăng nhập trên trang"
            
        # Đợi 0.6s để React xử lý state và mở khoá (enable) nút LOG IN
        time.sleep(0.6)
        
        # 2. Kiểm tra lại giá trị trên ô input (tránh bị React render đè) và tìm tọa độ nút LOG IN
        get_login_btn_js = """
        ((user, pass) => {
            function ensureInput(input, value) {
                if (!input || !value) return;
                if ((input.value || '').trim() !== value) {
                    input.focus();
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    if (setter) setter.call(input, value);
                    else input.value = value;
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }
            const allInputs = Array.from(document.querySelectorAll('input'));
            const userInput = document.querySelector('input[name="loginKey"]')
                || document.querySelector('input[autocomplete="username"]')
                || allInputs.find(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null);
            const passInput = document.querySelector('input[name="password"]')
                || document.querySelector('input[autocomplete="current-password"]')
                || allInputs.find(i => i.type === 'password' && i.offsetParent !== null);
            ensureInput(userInput, user);
            ensureInput(passInput, pass);

            const allElements = Array.from(document.querySelectorAll('button, div[role="button"], input[type="submit"]'));
            for (const el of allElements) {
                if (el.closest('footer') || el.closest('.footer')) continue;
                const t = (el.innerText || el.textContent || el.value || '').trim().toLowerCase();
                if (t === 'login' || t === 'log in' || t === 'đăng nhập') {
                    try {
                        el.removeAttribute('disabled');
                        el.disabled = false;
                    } catch(e) {}
                    el.scrollIntoView({block: 'center'});
                    const rect = el.getBoundingClientRect();
                    try { el.click(); } catch(e) {}
                    return {
                        success: true,
                        x: Math.round(rect.left + rect.width / 2),
                        y: Math.round(rect.top + rect.height / 2)
                    };
                }
            }
            return {success: false};
        })(%s, %s)
        """ % (json.dumps(username), json.dumps(password))
        ws.send(json.dumps({'id': 303, 'method': 'Runtime.evaluate', 'params': {'expression': get_login_btn_js, 'returnByValue': True}}))
        login_btn_coords = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', {})
        
        if login_btn_coords and login_btn_coords.get('success'):
            lx, ly = login_btn_coords['x'], login_btn_coords['y']
            ws.send(json.dumps({'id': 310, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseMoved', 'x': lx, 'y': ly}}))
            ws.recv()
            ws.send(json.dumps({'id': 311, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mousePressed', 'x': lx, 'y': ly, 'button': 'left', 'clickCount': 1}}))
            ws.recv()
            time.sleep(0.08)
            ws.send(json.dumps({'id': 312, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseReleased', 'x': lx, 'y': ly, 'button': 'left', 'clickCount': 1}}))
            ws.recv()
            
            time.sleep(0.3)
            ws.send(json.dumps({'id': 313, 'method': 'Input.dispatchKeyEvent', 'params': {'type': 'rawKeyDown', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13}}))
            ws.recv()
            ws.send(json.dumps({'id': 314, 'method': 'Input.dispatchKeyEvent', 'params': {'type': 'keyUp', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13}}))
            ws.recv()
            
            ws.close()
            return True, f"Đã điền User '{username}' + Pass & ấn nút LOG IN"
        else:
            ws.close()
            return False, "Không tìm thấy nút LOG IN trên trang để bấm"
    except Exception as e:
        return False, f"Lỗi đăng nhập bằng tài khoản: {e}"

def perform_auto_saved_account_login(ws_url, domain="shopee.ph", default_password="Khoa01@c", profile_path=None, fallback_username=None):
    """
    Điền Username + Password và đăng nhập vào Shopee (ƯU TIÊN SỐ 1):
    - Đợi trang web và form đăng nhập tải hoàn tất trước khi thao tác
    - Lấy Username từ: (1) Autofill trên form, (2) SQLite Login Data của profile, hoặc (3) fallback_username từ Google Sheet
    - Lấy Password từ: (1) Autofill trên form, (2) SQLite Login Data, hoặc (3) default_password (Khoa01@c)
    - Bơm giá trị vào React state bằng prototype setter và kích hoạt sự kiện input/change/blur
    - Đợi 0.6s cho React mở khoá nút "LOG IN", sau đó bấm nút 'LOG IN' (DOM click + CDP Trusted Mouse Click + Enter)
    """
    try:
        target_domain = (domain or "shopee.ph").strip().lstrip('.').lower()
        if target_domain == "all" or not target_domain:
            target_domain = "shopee.ph"

        # 0. Đọc thông tin đã lưu trong Login Data nếu có
        db_user, db_pass = None, None
        if profile_path:
            db_user, db_pass = extract_saved_credentials_from_profile_db(profile_path, domain=target_domain)

        # 1. Chờ trang tải hoàn tất form đăng nhập (tối đa 15 giây)
        form_ok, form_msg = wait_for_login_page_loaded(ws_url, timeout=15)
        if not form_ok:
            return False, f"Trang chưa tải xong form đăng nhập ({form_msg})", None

        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=20)
        
        # 2. Vòng lặp phát hiện các ô input và autofill của Chrome
        detect_script = """
        (() => {
            const allInputs = Array.from(document.querySelectorAll('input'));
            let userInput = document.querySelector('input[name="loginKey"]')
                || document.querySelector('input[autocomplete="username"]')
                || allInputs.find(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null)
                || document.querySelector('input[type="text"]');
            let passInput = document.querySelector('input[name="password"]')
                || document.querySelector('input[autocomplete="current-password"]')
                || allInputs.find(i => i.type === 'password' && i.offsetParent !== null)
                || document.querySelector('input[type="password"]');

            if (!userInput && !passInput) {
                return { ready: false, foundInputs: false };
            }

            let uVal = userInput ? (userInput.value || '').trim() : '';
            let pVal = passInput ? (passInput.value || '').trim() : '';

            // Kích hoạt focus nếu ô username còn trống để kích hoạt gợi ý/autofill của Chrome
            if (!uVal && userInput) {
                try { userInput.focus(); } catch(e) {}
                uVal = (userInput.value || '').trim();
                pVal = passInput ? (passInput.value || '').trim() : '';
            }

            return {
                ready: true,
                foundInputs: true,
                uVal: uVal,
                pVal: pVal
            };
        })()
        """
        
        creds = {}
        for attempt in range(4):
            ws.send(json.dumps({'id': 350 + attempt, 'method': 'Runtime.evaluate', 'params': {'expression': detect_script, 'returnByValue': True}}))
            raw = ws.recv()
            creds = json.loads(raw).get('result', {}).get('result', {}).get('value', {})
            if creds and creds.get('uVal'):
                break
            time.sleep(0.4)
            
        u_val = (creds.get('uVal') or '').strip()
        source_label = "lưu sẵn trên trình duyệt"
        if not u_val and db_user:
            u_val = db_user.strip()
            source_label = "Login Data trình duyệt"
        if not u_val and fallback_username:
            u_val = str(fallback_username).strip()
            source_label = "Google Sheet"
            
        if not u_val:
            ws.close()
            return False, "Không tìm thấy Username (trong trình duyệt hoặc Google Sheet)", None
            
        p_val = (creds.get('pVal') or '').strip()
        if not p_val:
            p_val = db_pass or default_password or "Khoa01@c"
        
        # 3. Giai đoạn 1: Điền giá trị User + Pass vào React state
        fill_script = """
        ((user, pass) => {
            function setReactInput(input, value) {
                if (!input || !value) return false;
                input.focus();
                const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                if (setter) {
                    setter.call(input, value);
                } else {
                    input.value = value;
                }
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
                input.dispatchEvent(new Event('blur', { bubbles: true }));
                return true;
            }

            const allInputs = Array.from(document.querySelectorAll('input'));
            let userInput = document.querySelector('input[name="loginKey"]')
                || document.querySelector('input[autocomplete="username"]')
                || allInputs.find(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null)
                || document.querySelector('input[type="text"]');
            let passInput = document.querySelector('input[name="password"]')
                || document.querySelector('input[autocomplete="current-password"]')
                || allInputs.find(i => i.type === 'password' && i.offsetParent !== null)
                || document.querySelector('input[type="password"]');

            if (!userInput && !passInput) {
                return { success: false };
            }

            const uOk = setReactInput(userInput, user);
            const pOk = setReactInput(passInput, pass);
            return { success: uOk && pOk };
        })(%s, %s)
        """ % (json.dumps(u_val), json.dumps(p_val))
        
        ws.send(json.dumps({'id': 359, 'method': 'Runtime.evaluate', 'params': {'expression': fill_script, 'returnByValue': True}}))
        ws.recv()
        
        # Đợi 0.6 giây cho React cập nhật state và enable nút LOG IN
        time.sleep(0.6)
        
        # 4. Giai đoạn 2: Đảm bảo ô input vẫn giữ đúng giá trị & Click nút LOG IN
        submit_script = """
        ((user, pass) => {
            function ensureReactInput(input, value) {
                if (!input || !value) return;
                if ((input.value || '').trim() !== value) {
                    input.focus();
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                    if (setter) setter.call(input, value);
                    else input.value = value;
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }

            const allInputs = Array.from(document.querySelectorAll('input'));
            let userInput = document.querySelector('input[name="loginKey"]')
                || document.querySelector('input[autocomplete="username"]')
                || allInputs.find(i => i.type !== 'password' && i.type !== 'hidden' && i.type !== 'checkbox' && i.type !== 'radio' && i.offsetParent !== null)
                || document.querySelector('input[type="text"]');
            let passInput = document.querySelector('input[name="password"]')
                || document.querySelector('input[autocomplete="current-password"]')
                || allInputs.find(i => i.type === 'password' && i.offsetParent !== null)
                || document.querySelector('input[type="password"]');

            ensureReactInput(userInput, user);
            ensureReactInput(passInput, pass);

            // Tìm nút LOG IN chính
            let targetBtn = Array.from(document.querySelectorAll('button, div[role="button"], input[type="submit"]')).find(b => {
                if (b.closest('footer') || b.closest('.footer')) return false;
                const t = (b.innerText || b.textContent || b.value || '').trim().toLowerCase();
                return t === 'log in' || t === 'login' || t === 'đăng nhập';
            }) || document.querySelector('button[type="submit"]') || document.querySelector('form button');

            if (targetBtn) {
                try {
                    targetBtn.removeAttribute('disabled');
                    targetBtn.disabled = false;
                } catch(e) {}

                targetBtn.scrollIntoView({block: 'center'});
                const rect = targetBtn.getBoundingClientRect();
                try { targetBtn.click(); } catch(e) {}

                return {
                    success: true,
                    btnFound: true,
                    x: Math.round(rect.left + rect.width / 2),
                    y: Math.round(rect.top + rect.height / 2),
                    user: user
                };
            }

            return {
                success: false,
                btnFound: false,
                user: user
            };
        })(%s, %s)
        """ % (json.dumps(u_val), json.dumps(p_val))
        
        ws.send(json.dumps({'id': 360, 'method': 'Runtime.evaluate', 'params': {'expression': submit_script, 'returnByValue': True}}))
        submit_res = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', {})
        
        if not submit_res or not submit_res.get('btnFound'):
            ws.close()
            return False, f"Đã điền tài khoản '{u_val}' nhưng không tìm thấy nút LOG IN trên trang", u_val

        lx, ly = submit_res['x'], submit_res['y']
        ws.send(json.dumps({'id': 361, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseMoved', 'x': lx, 'y': ly}}))
        ws.recv()
        ws.send(json.dumps({'id': 362, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mousePressed', 'x': lx, 'y': ly, 'button': 'left', 'clickCount': 1}}))
        ws.recv()
        time.sleep(0.08)
        ws.send(json.dumps({'id': 363, 'method': 'Input.dispatchMouseEvent', 'params': {'type': 'mouseReleased', 'x': lx, 'y': ly, 'button': 'left', 'clickCount': 1}}))
        ws.recv()
        
        time.sleep(0.3)
        ws.send(json.dumps({'id': 364, 'method': 'Input.dispatchKeyEvent', 'params': {'type': 'rawKeyDown', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13}}))
        ws.recv()
        ws.send(json.dumps({'id': 365, 'method': 'Input.dispatchKeyEvent', 'params': {'type': 'keyUp', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13}}))
        ws.recv()
        
        ws.close()
        return True, f"Đã điền User '{u_val}' + Pass ({source_label}) & ấn nút LOG IN", u_val
    except Exception as e:
        return False, f"Lỗi khi điền User + Pass: {e}", None

def check_captcha_or_otp_presence(ws_url):
    """
    Kiểm tra xem trang hiện tại có đang hiển thị Captcha kéo mảnh ghép, mã OTP, hoặc màn hình xác minh không.
    (Không coi màn hình traffic/error hay Page Unavailable là Captcha).
    """
    try:
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=5)
        check_js = """
        (() => {
            const url = window.location.href.toLowerCase();
            if (url.includes('/traffic/error') || url.includes('error?home_url')) {
                return { isVerification: false, isTrafficError: true };
            }
            if (url.includes('/captcha') || url.includes('/otp') || url.includes('/security')) {
                return { isVerification: true, type: 'url' };
            }
            const hasCaptchaEl = document.querySelector('iframe[src*="captcha"], div[class*="captcha"], div[class*="puzzle"], div[class*="security"], div[class*="vcode"], input[placeholder*="OTP"], input[placeholder*="code"], input[placeholder*="mã"], input[type="tel"]');
            if (hasCaptchaEl) {
                return { isVerification: true, type: 'element' };
            }
            const bodyText = (document.body.innerText || '').toLowerCase();
            if (bodyText.includes('page unavailable') || bodyText.includes('something went wrong')) {
                return { isVerification: false, isTrafficError: true };
            }
            if (bodyText.includes('xác minh') || bodyText.includes('verification') || bodyText.includes('captcha') || bodyText.includes('kéo mảnh ghép') || bodyText.includes('mã xác thực') || bodyText.includes('enter the code') || bodyText.includes('puzzle') || bodyText.includes('please slide') || bodyText.includes('drag the slider') || bodyText.includes('slide to complete')) {
                return { isVerification: true, type: 'text' };
            }
            return { isVerification: false };
        })()
        """
        ws.send(json.dumps({'id': 501, 'method': 'Runtime.evaluate', 'params': {'expression': check_js, 'returnByValue': True}}))
        res = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', {})
        ws.close()
        return res.get('isVerification', False)
    except Exception:
        return False

def detect_login_error_reason(ws_url):
    """
    Đọc thông báo lỗi đăng nhập đang hiển thị trên trang Shopee (ví dụ:
    'Invalid account or password. Please reset your password if you have trouble logging in.').
    Trả về chuỗi lý do ngắn gọn bằng tiếng Việt (vd: 'Sai user/pass') hoặc '' nếu không thấy lỗi.
    """
    try:
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=4)
        check_js = """
        (() => {
            const url = window.location.href.toLowerCase();
            const bodyText = (document.body.innerText || '').toLowerCase();
            if (url.includes('/traffic/error') || url.includes('error?home_url') || bodyText.includes('page unavailable') || bodyText.includes('something went wrong')) {
                return 'traffic_error';
            }
            const wrongCredKeywords = [
                'invalid account or password',
                'invalid account',
                'please reset your password',
                'account or password is incorrect',
                'account and/or password is incorrect',
                'incorrect password',
                'wrong password',
                'does not exist',
                'tài khoản hoặc mật khẩu không đúng',
                'sai mật khẩu',
                'tài khoản không tồn tại'
            ];
            if (wrongCredKeywords.some(k => bodyText.includes(k))) {
                return 'wrong_cred';
            }
            const bannedKeywords = [
                'account has been banned',
                'account is frozen',
                'account has been suspended',
                'account is disabled',
                'tài khoản bị khóa',
                'tài khoản đã bị khóa',
                'tài khoản bị hạn chế'
            ];
            if (bannedKeywords.some(k => bodyText.includes(k))) {
                return 'account_banned';
            }
            if (url.includes('buyer/login')) {
                const genericKeywords = [
                    'login failed',
                    'too many attempts',
                    'please try again later',
                    'đăng nhập không thành công'
                ];
                if (genericKeywords.some(k => bodyText.includes(k))) {
                    return 'login_failed';
                }
            }
            return '';
        })()
        """
        ws.send(json.dumps({'id': 502, 'method': 'Runtime.evaluate', 'params': {'expression': check_js, 'returnByValue': True}}))
        code = json.loads(ws.recv()).get('result', {}).get('result', {}).get('value', '')
        ws.close()
        reason_map = {
            'wrong_cred': 'Sai user/pass',
            'account_banned': 'Tài khoản bị khoá',
            'traffic_error': 'Lỗi Traffic/Mạng',
            'login_failed': 'Đăng nhập thất bại'
        }
        return reason_map.get(code, '')
    except Exception:
        return ''

def check_login_error_presence(ws_url):
    """
    Kiểm tra xem trang đăng nhập Shopee có hiển thị thông báo sai tài khoản/mật khẩu hay lỗi login không,
    để chuyển nhanh sang mật khẩu dự phòng (ví dụ Khoa01@c -> Khoa01@@c) mà không cần đợi hết 16 giây.
    """
    return bool(detect_login_error_reason(ws_url))

def extract_cookies_via_cdp(ws_url, target_domain=None, mobile_ua=False):
    """
    Kết nối CDP lấy cookie & User Agent.
    Sử dụng Network.getAllCookies để lấy trọn vẹn toàn bộ cookie của Shopee (kể cả khi ở trang traffic error).
    Sử dụng CSRF Pipeline 5 bước để đảm bảo luôn có csrftoken.
    """
    cookies_list = []
    user_agent = None
    
    try:
        # Nếu bật Mobile UA, ghi đè navigator trước
        if mobile_ua:
            ua_str = random_ua_string()
            override_navigator_via_cdp(ws_url, ua_str)
            bg_domain = target_domain if target_domain else "shopee.vn"
            try:
                ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
                ws.send(json.dumps({
                    "id": 22,
                    "method": "Page.navigate",
                    "params": {"url": f"https://{bg_domain}"}
                }))
                ws.recv()
                ws.close()
                time.sleep(4)
            except Exception:
                pass
        
        # 1. Lấy toàn bộ cookie qua CDP Network.getAllCookies
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
        try:
            ws.send(json.dumps({"id": 1, "method": "Network.getAllCookies"}))
            res = json.loads(ws.recv())
            cookies_list = res.get('result', {}).get('cookies', [])
        except Exception:
            cookies_list = []
            
        if not cookies_list:
            shopee_urls = [f"https://{domain}" for domain in SHOPEE_DOMAINS]
            cmd = {
                "id": 2,
                "method": "Network.getCookies",
                "params": {"urls": shopee_urls}
            }
            ws.send(json.dumps(cmd))
            res = json.loads(ws.recv())
            cookies_list = res.get('result', {}).get('cookies', [])
        ws.close()
        
        # CSRF Pipeline 5 bước (giống extension v3.0)
        has_csrf = any(c.get('name') == 'csrftoken' for c in cookies_list)
        if not has_csrf:
            # Xác định domain Shopee đang hoạt động
            bg_domain = target_domain if target_domain else "shopee.vn"
            if not target_domain:
                for c in cookies_list:
                    d = c.get('domain', '').lstrip('.')
                    for shopee_d in SHOPEE_DOMAINS:
                        if d == shopee_d or d.endswith('.' + shopee_d):
                            bg_domain = shopee_d
                            break
            
            # Thử trích xuất CSRF từ DOM/API trước (Bước 1-5)
            csrf_from_pipeline = extract_csrf_5_steps(ws_url, bg_domain)
            
            if csrf_from_pipeline:
                # Thêm csrf cookie thủ công vào danh sách
                cookies_list.append({
                    'name': 'csrftoken',
                    'value': csrf_from_pipeline,
                    'domain': f'.{bg_domain}'
                })
            else:
                # Fallback: Mở tab nền để buộc Shopee cấp cookie (cách cũ)
                try:
                    ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
                    create_cmd = {
                        "id": 10,
                        "method": "Target.createTarget",
                        "params": {"url": f"https://{bg_domain}"}
                    }
                    ws.send(json.dumps(create_cmd))
                    res_create = json.loads(ws.recv())
                    tab_target_id = res_create.get('result', {}).get('targetId')
                    
                    if tab_target_id:
                        time.sleep(5)
                        ws.send(json.dumps({
                            "id": 11,
                            "method": "Target.closeTarget",
                            "params": {"targetId": tab_target_id}
                        }))
                        ws.recv()
                        
                        # Re-fetch cookies
                        ws.send(json.dumps({"id": 12, "method": "Network.getAllCookies"}))
                        res_refetch = json.loads(ws.recv())
                        cookies_list = res_refetch.get('result', {}).get('cookies', [])
                    ws.close()
                except Exception as e:
                    print(f"    Fallback csrftoken via background tab error: {e}")
                
    except Exception as e:
        print(f"CDP cookie extraction error: {e}")
        
    try:
        # Get User Agent
        ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
        cmd_ua = {
            "id": 2,
            "method": "Browser.getVersion",
            "params": {}
        }
        ws.send(json.dumps(cmd_ua))
        res_ua = json.loads(ws.recv())
        user_agent = res_ua.get('result', {}).get('userAgent')
        ws.close()
    except Exception:
        pass
        
    return cookies_list, user_agent

# Danh sách các cookie thiết yếu của Shopee (chuẩn cho cả Tool MLS & EZAff)
ESSENTIAL_COOKIE_KEYS = [
    'csrftoken',
    'SPC_F',
    'SPC_CLIENTID',
    'REC_T_ID',
    'SPC_SI',
    'SPC_SEC_SI',
    'AC_CERT_D',
    'SPC_EC',
    'SPC_ST',
    'SPC_U',
    'SPC_R_T_ID',
    'SPC_R_T_IV',
    'SPC_T_ID',
    'SPC_T_IV'
]

def extract_profile_proxy(profile_info):
    """
    Trích xuất cấu hình Proxy từ đối tượng profile của Gemlogin API.
    Trả về chuỗi proxy đã làm sạch (hoặc chuỗi rỗng nếu không dùng proxy).
    """
    if not isinstance(profile_info, dict):
        return ""
    for key in ('raw_proxy', 'proxy', 'http_proxy', 'proxy_string'):
        val = profile_info.get(key)
        if val and isinstance(val, str):
            cleaned = val.strip().replace('|', ':').replace('\r', '').replace('\n', '')
            if cleaned.lower() not in ('none', 'null', 'no', 'false', 'without_proxy'):
                return cleaned
    return ""

def extract_saved_credentials_from_profile_db(profile_path, domain="shopee.ph"):
    """
    Đọc trực tiếp Username & Password Shopee đã lưu trong SQLite 'Default/Login Data' của profile Gemlogin.
    Trả về tuple (username, password) hoặc (None, None).
    """
    if not profile_path or not os.path.exists(profile_path):
        return None, None
    target_domain = (domain or "shopee.ph").strip().lstrip('.').lower()
    if target_domain == "all" or not target_domain:
        target_domain = "shopee.ph"

    login_db = os.path.join(profile_path, "Default", "Login Data")
    if not os.path.exists(login_db):
        return None, None

    import tempfile
    tmp_db = None
    try:
        fd, tmp_db = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        shutil.copy2(login_db, tmp_db)
        conn = sqlite3.connect(tmp_db)
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT origin_url, username_value, password_value FROM logins WHERE username_value != '' ORDER BY date_last_used DESC"
        ).fetchall()
        conn.close()
        
        def parse_pw(p):
            if isinstance(p, bytes):
                try:
                    s = p.decode('utf-8')
                    if s and not s.startswith('v10'):
                        return s.strip()
                except Exception:
                    pass
            elif isinstance(p, str) and p:
                return p.strip()
            return ""

        # Ưu tiên 1: Khớp chính xác target_domain (ví dụ shopee.ph hoặc shopee.com.my)
        for orig, usr, pw_raw in rows:
            if target_domain in (orig or "").lower() and usr and usr.strip():
                pw = parse_pw(pw_raw)
                return usr.strip(), pw
                
        # Chỉ fallback sang domain shopee khác khi người dùng không chọn domain cụ thể (ALL)
        if not domain or str(domain).strip().lower() == "all":
            for orig, usr, pw_raw in rows:
                if "shopee." in (orig or "").lower() and usr and usr.strip():
                    pw = parse_pw(pw_raw)
                    return usr.strip(), pw
    except Exception:
        pass
    finally:
        if tmp_db and os.path.exists(tmp_db):
            try:
                os.remove(tmp_db)
            except Exception:
                pass
    return None, None

def extract_saved_username_from_profile_db(profile_path, domain="shopee.ph"):
    """
    Đọc trực tiếp Username Shopee đã lưu trong file SQLite 'Default/Login Data' của profile Gemlogin.
    """
    u, _ = extract_saved_credentials_from_profile_db(profile_path, domain=domain)
    return u or ""

def extract_cookie_from_extension(debug_addr, domain="shopee.ph"):
    """
    Trích xuất cookie đã bắt được trực tiếp từ Extension Shopee Cookie (Tiger 10):
    1. Quét /json của cổng CDP để tìm target service_worker hoặc background_page của extension
    2. Gọi Runtime.evaluate đọc 'rawHeaderCookie_<domain>' hoặc 'latestCookie' từ chrome.storage.local
    3. Chuẩn hóa format Tiger 10 và trả về chuỗi cookie hoàn chỉnh (nếu có và hợp lệ)
    """
    if not debug_addr:
        return None
    try:
        target_domain = (domain or "shopee.ph").strip().lstrip('.').lower()
        if target_domain == "all" or not target_domain:
            target_domain = "shopee.ph"
            
        url = f"http://{debug_addr}/json"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=3) as resp:
            targets = json.loads(resp.read().decode('utf-8'))
            
        ext_ws_url = None
        for t in targets:
            t_type = t.get('type')
            t_url = t.get('url', '')
            if (t_type in ('service_worker', 'background_page', 'other') and 'chrome-extension://' in t_url) or ('background.js' in t_url):
                ext_ws_url = t.get('webSocketDebuggerUrl')
                if ext_ws_url:
                    break
                    
        if not ext_ws_url:
            return None
            
        ws = websocket.create_connection(ext_ws_url, suppress_origin=True, timeout=5)
        js_eval = f"""
        new Promise(resolve => {{
            chrome.storage.local.get(['latestCookie', 'rawHeaderCookie_{target_domain}'], res => {{
                resolve(res['rawHeaderCookie_{target_domain}'] || res['latestCookie'] || '');
            }});
        }})
        """
        ws.send(json.dumps({'id': 888, 'method': 'Runtime.evaluate', 'params': {'expression': js_eval, 'awaitPromise': True, 'returnByValue': True}}))
        raw = ws.recv()
        ws.close()
        
        res = json.loads(raw)
        cookie_val = res.get('result', {}).get('result', {}).get('value')
        if cookie_val and isinstance(cookie_val, str) and any(k in cookie_val for k in ['SPC_EC=', 'SPC_ST=', 'SPC_U=']):
            cookie_val = cookie_val.strip()
            if "shopee_app_version=" not in cookie_val:
                suffix = build_extension_suffix(target_domain, has_language=("language=" in cookie_val))
                cookie_val = cookie_val.rstrip("; ") + suffix
            return cookie_val
    except Exception:
        pass
    return None

def fetch_shopee_username(cookie_str, domain="shopee.ph", ws_url=None, profile_path=None):
    """
    Tự động lấy Username Shopee thật của tài khoản đang đăng nhập:
    - Bước 0: Đọc trực tiếp từ cơ sở dữ liệu 'Default/Login Data' của profile Gemlogin (nhanh & chính xác 100%)
    - Bước 1: Gọi trực tiếp API https://<domain>/api/v4/account/basic/get_account_info bằng Cookie
    - Bước 2 (Dự phòng): Nếu có ws_url (CDP), gọi fetch trực tiếp bên trong tab trình duyệt
    Trả về username (str) hoặc "" nếu không lấy được.
    """
    target_domain = (domain or "shopee.ph").strip().lstrip('.')
    if target_domain == "ALL" or not target_domain:
        target_domain = "shopee.ph"

    # Bước 0: Đọc từ SQLite Login Data của profile
    if profile_path:
        db_user = extract_saved_username_from_profile_db(profile_path, domain=target_domain)
        if db_user:
            return db_user

    # Bước 1: Gọi trực tiếp qua HTTP request với Cookie
    if cookie_str:
        try:
            api_url = f"https://{target_domain}/api/v4/account/basic/get_account_info"
            req = urllib.request.Request(
                api_url,
                headers={
                    "Cookie": cookie_str,
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
                    "Accept": "application/json",
                    "Referer": f"https://{target_domain}/"
                }
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                if resp.status == 200:
                    body = json.loads(resp.read().decode('utf-8', errors='ignore'))
                    data = body.get('data') or {}
                    uname = (data.get('username') or '').strip()
                    if uname:
                        return uname
        except Exception:
            pass

    # Bước 2: Gọi qua trình duyệt đang mở bằng CDP Runtime.evaluate
    if ws_url:
        try:
            ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=6)
            js_code = """
            (async function() {
                try {
                    const r = await fetch('https://%s/api/v4/account/basic/get_account_info', {
                        method: 'GET',
                        credentials: 'include'
                    });
                    const j = await r.json();
                    return (j && j.data && j.data.username) ? String(j.data.username).trim() : '';
                } catch(e) {
                    return '';
                }
            })()
            """ % target_domain
            ws.send(json.dumps({
                "id": 777,
                "method": "Runtime.evaluate",
                "params": {"expression": js_code, "returnByValue": True, "awaitPromise": True}
            }))
            res = json.loads(ws.recv())
            ws.close()
            uname = (res.get('result', {}).get('result', {}).get('value') or '').strip()
            if uname:
                return uname
        except Exception:
            pass

    return ""

def build_export_line(fmt, p_name, cookie_str, username="", password="", proxy="", domain=None):
    """
    Định dạng dòng xuất ra file TXT theo chế độ người dùng chọn:
    - 'Profile|Cookie|User|Pass|Proxy (EZAff)' (5 cột chuẩn tích hợp Tool Tuấn Anh / EZAff)
    - 'Tên|Cookie' (2 cột)
    - 'Chỉ Cookie' (1 cột)
    Tên lưu ra file TXT có dạng <Mã Quốc Gia><Tên Profile> (ví dụ: PHPH5001).
    """
    fmt_str = (fmt or "").strip()
    if "Chỉ Cookie" in fmt_str or fmt_str.lower() == "cookie_only":
        return f"{cookie_str}"
    qg = get_country_code(domain).upper() if domain else ""
    export_name = f"{qg}{p_name}"
    if "User|Pass" in fmt_str or "EZAff" in fmt_str or fmt_str.lower() == "ezaff":
        return f"{export_name}|{cookie_str}|{username or ''}|{password or ''}|{proxy or ''}"
    return f"{export_name}|{cookie_str}"

def _extract_txt_record_key(line):
    """
    Lấy khoá nhận diện duy nhất của 1 dòng trong file TXT cookie để so sánh trùng lặp:
    - Định dạng có dấu '|' (Tên|Cookie hoặc Profile|Cookie|User|Pass|Proxy): dùng cột đầu tiên (VD: PHPH5001)
    - Định dạng Chỉ Cookie: dùng SPC_U=<uid> (nếu có), nếu không thì dùng toàn bộ chuỗi cookie.
    """
    s = (line or "").strip()
    if not s:
        return None
    if "|" in s:
        head = s.split("|", 1)[0].strip().upper()
        if head:
            return ("name", head)
    m = re.search(r'(?:^|;\s*)SPC_U=([^;\s]+)', s)
    if m:
        return ("spc_u", m.group(1).strip())
    return ("raw", s)

def upsert_txt_cookie_line(output_file, out_line, lock=None):
    """
    Ghi 1 dòng cookie vào file TXT:
    - Luôn giữ nguyên dữ liệu đã có trong file (không xoá nội dung cũ).
    - Nếu phát hiện dòng trùng khoá (trùng tên profile như PHPH5001 hoặc trùng SPC_U) -> ghi đè tại chỗ (và loại bỏ bản trùng thừa).
    - Nếu chưa tồn tại -> ghi nối tiếp vào cuối file.
    Trả về 'updated' (ghi đè) hoặc 'appended' (ghi nối tiếp).
    """
    import threading
    new_line = (out_line or "").strip()
    if not new_line:
        return "skipped"

    def _do_upsert():
        parent_dir = os.path.dirname(os.path.abspath(output_file))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        existing_lines = []
        if os.path.exists(output_file):
            with open(output_file, "r", encoding="utf-8", errors="ignore") as f:
                existing_lines = [ln.rstrip("\r\n") for ln in f if ln.strip()]

        new_key = _extract_txt_record_key(new_line)
        updated_lines = []
        replaced = False

        for ln in existing_lines:
            if new_key is not None and _extract_txt_record_key(ln) == new_key:
                if not replaced:
                    updated_lines.append(new_line)
                    replaced = True
                continue
            updated_lines.append(ln)

        if not replaced:
            updated_lines.append(new_line)

        content = "\n".join(updated_lines) + "\n"
        tmp_path = f"{output_file}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            with open(tmp_path, "w", encoding="utf-8", newline="\n") as tf:
                tf.write(content)
            os.replace(tmp_path, output_file)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            with open(output_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)

        return "updated" if replaced else "appended"

    if lock is not None:
        with lock:
            return _do_upsert()
    return _do_upsert()

def get_country_code(domain):
    domain = (domain or "").lower()
    if "shopee.vn" in domain: return "vn"
    if "shopee.ph" in domain: return "ph"
    if "shopee.com.my" in domain or "shopee.my" in domain: return "my"
    if "shopee.co.id" in domain or "shopee.id" in domain: return "id"
    if "shopee.co.th" in domain or "shopee.th" in domain: return "th"
    if "shopee.tw" in domain: return "tw"
    if "shopee.sg" in domain: return "sg"
    return "ph"

def format_cookies(cookies_list, target_domain=None, clean_mode=True):
    """
    Nhóm cookie theo tên miền và định dạng chuỗi cookie.
    Trả về dictionary {domain: (cookie_string, is_logged_in)}.
    - target_domain: Chỉ lấy cookie của tên miền được chọn (hoặc None/ALL để lấy tất cả).
    - clean_mode=True: Chế độ tinh gọn (chuẩn PH3001), chỉ giữ lại các token cốt lõi và app signature,
      loại bỏ toàn bộ cookie rác (_ga, _fbp, ds, shopee_webUnique_ccd...) giúp tránh lỗi HTTP 403 trên Tool MLS.
    """
    domain_cookies = {}
    
    for cookie in cookies_list:
        domain = cookie.get('domain', '')
        # Normalize domain (.shopee.vn -> shopee.vn)
        norm_domain = domain.lstrip('.')
        
        # Check if domain belongs to shopee
        matched_domain = None
        for d in SHOPEE_DOMAINS:
            if norm_domain == d or norm_domain.endswith('.' + d):
                matched_domain = d
                break
                
        if not matched_domain:
            continue
            
        if target_domain and target_domain != "ALL" and matched_domain != target_domain:
            continue
            
        if matched_domain not in domain_cookies:
            domain_cookies[matched_domain] = []
            
        domain_cookies[matched_domain].append(cookie)
        
    formatted_results = {}
    for domain, cookies in domain_cookies.items():
        cookie_map = {}
        is_logged_in = False
        
        for c in cookies:
            name = c.get('name')
            value = c.get('value')
            if name and value:
                cookie_map[name] = value
                
            # Logged in indicators
            if name in ['SPC_EC', 'SPC_U', 'SPC_ST']:
                is_logged_in = True
                
        cookie_parts = []
        
        # 1. csrftoken luôn đặt ở đầu tiên
        if 'csrftoken' in cookie_map:
            cookie_parts.append(f"csrftoken={cookie_map['csrftoken']}")
            
        if clean_mode:
            # Chế độ tinh gọn: chỉ lấy các token cần thiết theo thứ tự chuẩn PH3001
            for k in ESSENTIAL_COOKIE_KEYS:
                if k != 'csrftoken' and k in cookie_map:
                    cookie_parts.append(f"{k}={cookie_map[k]}")
        else:
            # Chế độ đầy đủ: lấy toàn bộ cookie
            for k, v in cookie_map.items():
                if k != 'csrftoken':
                    cookie_parts.append(f"{k}={v}")
                    
        cookie_str = "; ".join(cookie_parts)
        suffix = build_extension_suffix(domain, has_language=('language=' in cookie_str))
        if cookie_str:
            cookie_str += suffix
        else:
            cookie_str = suffix.lstrip('; ')
            
        formatted_results[domain] = (cookie_str, is_logged_in)
        
    return formatted_results

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Tự động trích xuất Cookie Shopee từ các profile Gemlogin.")
    parser.add_argument("--limit", type=int, default=0, help="Giới hạn số lượng profile xử lý (0 = tất cả).")
    parser.add_argument("--batch", type=int, default=5, help="Số lượng profile mở đồng thời tối đa.")
    parser.add_argument("--country", type=str, default="ALL", help="Quốc gia lấy cookie (VN, PH, MY, ID, TH, TW hoặc ALL).")
    parser.add_argument("--mobile-ua", action="store_true", default=False, help="Bật giả lập Mobile UA (bypass anti-bot Shopee).")
    parser.add_argument("--full-cookies", action="store_true", default=False, help="Lấy toàn bộ cookie thô (mặc định là lấy tinh gọn chuẩn PH3001 cho Tool MLS).")
    parser.add_argument("--format", type=str, default="ezaff", help="Định dạng TXT: 'ezaff' (profile|cookie|username|pass|proxy), 'name_cookie' (profile|cookie), 'cookie_only' (cookie).")
    parser.add_argument("--password", type=str, default="Khoa01@c", help="Mật khẩu Shopee mặc định xuất kèm file (mặc định: Khoa01@c).")
    parser.add_argument("--output", type=str, default="shopee_cookies.txt", help="Tên file lưu kết quả (.txt hoặc .csv).")
    args = parser.parse_args()

    country_map = {
        "ALL": None,
        "VN": "shopee.vn",
        "PH": "shopee.ph",
        "MY": "shopee.com.my",
        "ID": "shopee.co.id",
        "TH": "shopee.co.th",
        "TW": "shopee.tw"
    }
    target_domain = country_map.get(args.country.upper(), None)

    print("=== Tool Lấy Cookie Shopee tự động từ Gemlogin ===")
    print(f"Quét API Gemlogin tại: {GEMLOGIN_API}")
    if target_domain:
        print(f"Lọc cookie cho quốc gia: {args.country.upper()} ({target_domain})")
    else:
        print("Lấy cookie cho tất cả quốc gia (Shopee domains)")
    
    # 1. Lấy danh sách profile từ API
    profiles = api_get_profiles()
    if not profiles:
        print("Không có profile nào được tìm thấy hoặc không thể kết nối tới Gemlogin API.")
        return
        
    print(f"Đã tìm thấy tổng cộng {len(profiles)} profile.")
    
    # Giới hạn số lượng profile nếu có tham số limit
    if args.limit > 0:
        profiles = profiles[:args.limit]
        print(f"Chỉ xử lý giới hạn {args.limit} profile đầu tiên.")
        
    # 2. Phát hiện các profile đang chạy sẵn trên máy để không đóng sau khi xong
    running_before = get_running_profiles()
    print(f"Phát hiện {len(running_before)} profile đang chạy sẵn trên máy: {list(running_before)}")
    
    # Chuẩn bị file kết quả (hỗ trợ .txt upsert ghi đè trùng/nối tiếp và .csv)
    is_txt = args.output.endswith('.txt')
    
    if not is_txt:
        csv_file = open(args.output, mode="w", encoding="utf-8", newline="")
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(["Profile ID", "Profile Name", "Domain", "Status", "Cookie", "User Agent", "Exported At"])

    processed_count = 0
    success_count = 0
    
    # Xử lý theo đợt (Batching)
    batch_size = args.batch
    for i in range(0, len(profiles), batch_size):
        batch = profiles[i:i+batch_size]
        print(f"\n--- Đang xử lý nhóm profile {i+1} đến {min(i+batch_size, len(profiles))} ---")
        
        opened_in_batch = []
        
        # 1. Khởi động tất cả các profile trong đợt này
        for p in batch:
            p_id = p['id']
            p_name = p['name']
            
            is_already_running = p_id in running_before
            status_str = "đang chạy sẵn" if is_already_running else "đang đóng, đang mở..."
            print(f"Profile [{p_id}] {p_name} ({status_str})")
            
            addr, _ = api_start_profile(p_id)
            if addr:
                opened_in_batch.append({
                    "id": p_id,
                    "name": p_name,
                    "profile": p,
                    "addr": addr,
                    "already_running": is_already_running
                })
            else:
                print(f"❌ Không thể khởi động profile [{p_id}] {p_name}")
                
        # Đợi một chút để trình duyệt của các profile khởi động hoàn chỉnh
        time.sleep(2)
        
        # 2. Kết nối và lấy cookie cho các profile đã mở thành công
        for item in opened_in_batch:
            p_id = item['id']
            p_name = item['name']
            p_obj = item.get('profile', {})
            addr = item['addr']
            
            print(f"-> Đang kết nối tới [{p_id}] {p_name} ({addr})...")
            ws_url = get_websocket_url(addr)
            if not ws_url:
                print(f"❌ Không lấy được WebSocket cho [{p_id}] {p_name}")
                continue
                
            cookies_list, ua = extract_cookies_via_cdp(ws_url, target_domain=target_domain, mobile_ua=args.mobile_ua)
            if not cookies_list:
                print(f"⚠️ Không tìm thấy cookie Shopee nào trong [{p_id}] {p_name}")
                continue
                
            formatted = format_cookies(cookies_list, target_domain=target_domain, clean_mode=not args.full_cookies)
            if not formatted:
                print(f"⚠️ Không tìm thấy cookie khớp tên miền Shopee trong [{p_id}] {p_name}")
                continue
                
            # Lưu các cookie tìm được vào file
            proxy_str = extract_profile_proxy(p_obj)
            wrote_any = False
            for domain, (cookie_str, logged_in) in formatted.items():
                if not logged_in:
                    print(f"   ⚠️ Bỏ qua [{domain}] của {p_name}: Chưa đăng nhập Shopee (thiếu SPC_ST/SPC_U)")
                    continue
                uname = ""
                if args.format.lower() == "ezaff":
                    uname = fetch_shopee_username(cookie_str, domain=domain, ws_url=ws_url)
                if is_txt:
                    out_line = build_export_line(args.format, p_name, cookie_str, username=uname, password=args.password, proxy=proxy_str, domain=domain or target_domain)
                    action = upsert_txt_cookie_line(args.output, out_line)
                    act_lbl = "ghi đè" if action == "updated" else "nối tiếp"
                    print(f"   ✅ Đã lấy cookie [{domain}] ({act_lbl}) -> {p_name} | User: {uname or '(trống)'} | Proxy: {proxy_str or 'Không'}")
                else:
                    login_status = "Logged In" if logged_in else "Not Logged In"
                    csv_writer.writerow([
                        p_id,
                        p_name,
                        domain,
                        login_status,
                        cookie_str,
                        ua or "",
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    ])
                    print(f"   ✅ Đã lấy cookie [{domain}] [{login_status}]")
                wrote_any = True
                
            if wrote_any:
                success_count += 1
                if not is_txt:
                    csv_file.flush() # Đẩy dữ liệu xuống đĩa ngay lập tức
            
        # 3. Đóng các profile được mở bởi script (không đóng các profile chạy sẵn)
        for item in opened_in_batch:
            p_id = item['id']
            p_name = item['name']
            if not item['already_running']:
                print(f"<- Đang tự động đóng profile [{p_id}] {p_name}...")
                api_close_profile(p_id)
                time.sleep(0.5)
                
        processed_count += len(batch)
        
    if not is_txt:
        csv_file.close()
    print(f"\n=== Hoàn thành! ===")
    print(f"Đã xử lý: {processed_count} profile.")
    print(f"Thành công trích xuất: {success_count} profile.")
    print(f"Kết quả được lưu tại: {os.path.abspath(args.output)}")

if __name__ == "__main__":
    main()
