# app.py (VERSI REVISI - STRUKTUR ASLI TETAP + FITUR LOGIN)
from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from flask_socketio import SocketIO, emit
import requests
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
import re
import time
import threading
from datetime import datetime
import urllib3
import os
import random
import urllib.parse
from functools import wraps # Tambahan untuk login decorator

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==============================
# CONFIG
# ==============================
WUG_BASE_URL = os.getenv("WUG_BASE_URL", "http://202.150.156.52:8999")
WUG_USERNAME = os.getenv("WUG_USERNAME", "diskominfo-bks")
WUG_PASSWORD = os.getenv("WUG_PASSWORD", "diskominfobks2021!!;")
NAGIOS_URL = os.getenv("NAGIOS_URL", "https://diskominfobki-nagios.cyberplus.net.id/nagios/cgi-bin/status.cgi")
NAGIOS_USER = os.getenv("NAGIOS_USER", "chief-diskominfo")
NAGIOS_PASS = os.getenv("NAGIOS_PASS", "aWP32TI38Y6y")
NAGIOS_COOKIE_VAL = "6662e186" 

LIV_URL = "http://monitor.liv.co.id/map.asp"
LIV_USER = "diskominfobks"
LIV_PASS = "diskominfostandi"
LIV_MAPS = [
    "Kelurahan.wup",
    "Kecamatan.wup",
    "UPP%20UPTD%20PP.wup"
]
LIV_REFRESH_INTERVAL = 30

MOCK_MODE = os.getenv("MOCK", "0") == "1"
WUG_REFRESH_INTERVAL = 30 
NAGIOS_REFRESH_INTERVAL = 30 

# [INSERT] User Config untuk Login
USERS = {
    "admin": "admin123" # Username & Password Hardcoded
}

# ==============================
# WUG Monitor (INTEGRATED HYBRID LOGIC)
# ==============================
class WhatsUpMonitor:
    def __init__(self):
        self.base_url = WUG_BASE_URL
        self.session = requests.Session()
        self.stats = {
            'total': 0, 'up': 0, 'down': 0, 'warning': 0,
            'last_update': '', 'error': None
        }
        self.cookies_dict = {
            'sCookieTest': 'Enabled',
            'nNextFormHistoryIndex': '9',
            'oFormSubmitHistory': '%7BE6B5F7AF-5E05-4918-852F-33A200932BCE%7D%3A%3A0%2C%7B37288C92-5E60-4FC9-910C-798DD7C6B3D4%7D%3A%3A0%2C%7BA6D9427C-90B4-4971-B116-EEFFA53E2FEC%7D%3A%3A0%2C%7B0D6A155C-9B91-4769-A825-22D26F3A1210%7D%3A%3A0%2C%7B1B4FE1BC-E757-4D0E-B75B-87810538A7DF%7D%3A%3A0%2C%7B92C176A1-A329-4405-A5C6-9A34B585BC75%7D%3A%3A0%2C%7B6B49E704-2F6D-4DCC-A290-1E035850A1EF%7D%3A%3A0%2C%7B9EE77611-AC0B-4570-949F-86C810677EF7%7D%3A%3A0%2C%7B6C57B39A-43EF-4F73-A4B9-5487A8D1D98C%7D%3A%3A0%2C%7BD722CB65-AF43-4ACB-BDDD-9C40273C37F6%7D%3A%3A0',
            'Jssupported': 'true',
            'Ipswitch': '{3C6F6178-0C82-4632-9EA7-387B9D4F5C20}',
            'sDefaultApplication': 'WhatsUp'
        }

    def attempt_auto_login(self):
        try:
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] WUG: Mencoba login otomatis...")
            login_url = f"{self.base_url}/NmConsole/CoreNm/User/DlgUserLogin/DlgUserLogin.asp"
            
            self.session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:144.0) Gecko/20100101 Firefox/144.0',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            })
            
            r = self.session.get(login_url, verify=False, timeout=20)
            if r.status_code != 200:
                print(f"WUG Login GET Failed: {r.status_code}")
                return False

            viewstate_match = re.search(r'name="__VIEWSTATE"\s+value="([^"]*)"', r.text)
            formid_match = re.search(r'name="__FORMID"\s+value="([^"]*)"', r.text)
            viewstate = viewstate_match.group(1) if viewstate_match else ""
            formid = formid_match.group(1) if formid_match else ''

            payload = {
                "DlgUserLogin.sUserName": WUG_USERNAME,
                "DlgUserLogin.sPassword": WUG_PASSWORD,
                "DlgUserLogin.oComboDefaultApplication": "WhatsUp",
                "DlgUserLogin.VISITEDFORM": "visited",
                "__EVENTTYPE": "ButtonPressed",
                "__EVENTTARGET": "DlgUserLogin.oButtonLogin",
                "__SOURCEFORM": "DlgUserLogin",
                "__VIEWSTATE": viewstate,
                "__FORMID": formid,
            }

            self.session.post(login_url, data=payload, headers={"Content-Type": "application/x-www-form-urlencoded", "Referer": login_url}, verify=False, timeout=30)

            if "Ipswitch" in self.session.cookies:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] WUG Login Berhasil - Cookie diperbarui.")
                self.cookies_dict.update(dict(self.session.cookies))
                return True
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] WUG Login Gagal (No Cookie). Menggunakan Cookie Statis.")
                return False

        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] WUG Login Error: {e}")
            return False

    def setup_session(self):
        if not self.attempt_auto_login():
             print(f"[{datetime.now().strftime('%H:%M:%S')}] WUG: Menggunakan Fallback Cookies.")
        
        self.session.cookies.clear()
        self.session.cookies.update(self.cookies_dict)

    def get_initial_page_data(self, group_id='2954'):
        try:
            url = f"{self.base_url}/NmConsole/DeviceManagement/DeviceList/DeviceList.asp"
            params = {'DeviceList.nDeviceGroupID': group_id}
            r = self.session.get(url, params=params, verify=False, timeout=20)
            
            viewstate = re.search(r'name="__VIEWSTATE"\s+value="([^"]*)"', r.text)
            formid = re.search(r'name="__FORMID"\s+value="([^"]*)"', r.text)
            return {
                'viewstate': viewstate.group(1) if viewstate else '',
                'formid': formid.group(1) if formid else '{ABB09DC7-2AEC-4085-ACF7-D9397E3D5EF9}:1762442795744',
            }
        except Exception as e:
            print(f"WUG Initial Page Error: {e}")
            return {'viewstate': '', 'formid': ''}

    def fetch_devices(self, group_id='2954'):
        try:
            self.stats['error'] = None
            self.setup_session()
            page_data = self.get_initial_page_data(group_id)

            url = f"{self.base_url}/NmConsole/DeviceManagement/DeviceList/DeviceList.asp"
            post_data = {
                'DeviceList.nDeviceGroupID': group_id, 'DeviceList.oListDevices': '',
                'DeviceList.oEditFindDevice': '', 'DeviceList.oComboSearchType': '0',
                'HomeWorkspace.VISITEDFORM': 'visited', '__EVENTTYPE': 'LinkButtonPressed',
                '__EVENTTARGET': 'DeviceList.oButtonDevices', '__EVENTARGUMENT': '',
                'DeviceList.VISITEDFORM': 'visited', '__SOURCEFORM': 'DeviceList',
                '__VIEWSTATE': page_data['viewstate'], '__FORMID': page_data['formid']
            }

            r = self.session.post(url, data=post_data, params={'DeviceList.nDeviceGroupID': group_id}, 
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": self.base_url,
                                          "Referer": f"{self.base_url}/NmConsole/DeviceManagement/DeviceList/DeviceList.asp?DeviceList.nDeviceGroupID={group_id}"
                                 }, verify=False, timeout=60)

            if r.status_code == 200:
                devices = self.parse_devices(r.text)
                
                self.stats.update({
                    'total': len(devices),
                    'up': sum(1 for d in devices if d['status_type'] == 'up'),
                    'down': sum(1 for d in devices if d['status_type'] == 'down'),
                    'warning': sum(1 for d in devices if d['status_type'] == 'warning'),
                    'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'error': None
                })
                
                print(f"[{datetime.now().strftime('%H:%M:%S')}] WUG: Berhasil mengambil {len(devices)} device.")
                return devices[:315]
            else:
                raise Exception(f"POST DeviceList failed: {r.status_code}")

        except Exception as e:
            error_msg = f"Fetch WUG gagal: {str(e)}"
            self.stats['error'] = error_msg
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ WUG Fetch Error: {error_msg}")
            return []

    def parse_devices(self, html):
        devices = []
        soup = BeautifulSoup(html, 'html.parser')
        rows = soup.find_all('div', attrs={'id': re.compile(r'^Row:\d+:oListDevices$')})

        for row in rows:
            try:
                cols = row.find_all('div', attrs={'id': re.compile(r'Col:\d+:oListDevices')})
                if len(cols) < 5: continue
                
                col_texts = [col.get_text(strip=True) for col in cols]
                
                display_name = col_texts[0]
                if not display_name or display_name.lower() in ['display name', '']: continue

                host_name = col_texts[1]
                address = col_texts[2]
                device_type = col_texts[3]
                
                status_col = cols[4]
                raw_status = status_col.get('title', '').strip() or col_texts[4].strip()
                
                status_type = 'up'
                status = 'AKTIF' # Revisi Label

                if not raw_status:
                    pass
                elif 'down' in raw_status.lower():
                    status_type = 'down'; status = 'DOWN'
                elif 'warning' in raw_status.lower() or 'degraded' in raw_status.lower():
                    status_type = 'warning'; status = 'WARNING'
                else:
                    status = raw_status

                devices.append({
                    'display_name': display_name, 'host_name': host_name,
                    'address': address, 'device_type': device_type,
                    'status': status, 'status_type': status_type,
                    'last_check': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })
            except Exception:
                continue
        return devices


# ==============================
# Nagios Scraper
# ==============================
def scrape_nagios():
    try:
        BASE_URL = NAGIOS_URL
        USERNAME = NAGIOS_USER
        PASSWORD = NAGIOS_PASS
        HEADERS = {"User-Agent": "Mozilla/5.0"}
        COOKIES = {"nagios_session": NAGIOS_COOKIE_VAL}
        AUTH = (USERNAME, PASSWORD)

        def extract_time_info(text):
            patterns = [r"\d{1,2}-\d{1,2}-\d{4}\s+\d{2}:\d{2}:\d{2}", 
                        r"[A-Z][a-z]{2,8}\s+\d{1,2},\s+\d{4}\s+\d{2}:\d{2}:\d{2}"] 
            for p in patterns:
                m = re.search(p, text)
                if m: return m.group(0)
            return "-"

        def get_host_table_from_url(target_url):
            try:
                r = requests.get(target_url, auth=AUTH, headers=HEADERS, cookies=COOKIES, verify=False, timeout=20)
                r.raise_for_status()
                soup = BeautifulSoup(r.text, "html.parser")
                rows = []

                for table in soup.find_all("table"):
                    for tr in table.find_all("tr"):
                        td = [t.get_text(" ", strip=True) for t in tr.find_all("td")]
                        if len(td) < 2: continue
                        
                        host = td[0].strip()
                        text_all = " ".join(td).upper()

                        if re.search(r"OK\s+WARNING\s+UNKNOWN\s+CRITICAL\s+PENDING", text_all): continue
                        if host.upper() in ["HOST", "STATUS", "SUMMARY", "TOTAL", "HOST STATUS SUMMARY"]: continue
                        
                        if "UP" in text_all and "DOWN" in text_all and "UNREACHABLE" in text_all and "PENDING" in text_all:
                            continue
                        
                        if not host or host.startswith("Ok Warning"): continue

                        status = "PENDING"
                        if any(x in text_all for x in ["UP", "PING OK", "OK -"]): status = "AKTIF" # Revisi Label
                        elif any(x in text_all for x in ["DOWN", "CRITICAL", "TIMEOUT", "CONNECTION REFUSED"]): status = "DOWN"
                        elif "UNREACHABLE" in text_all: status = "UNREACHABLE"
                        elif "PENDING" in text_all: status = "PENDING"
                        else: continue

                        time_info = extract_time_info(" ".join(td))
                        rows.append((host, status, time_info))
                return rows
            except Exception as e:
                print(f"Nagios Page Error: {e}")
                return []

        def get_all_pages(base_link):
            all_rows = []
            page = 0
            while True:
                if "&expand=1" not in base_link:
                    url = f"{base_link}&start={page * 100}&expand=1"
                else:
                    url = f"{base_link}&start={page * 100}"
                
                rows = get_host_table_from_url(url)
                if not rows: break
                all_rows.extend(rows)
                if len(rows) < 100: break
                page += 1
                time.sleep(0.3) 
            return all_rows

        print(f"[{datetime.now().strftime('%H:%M:%S')}] 📡 Nagios: Memulai scraping...")
        all_hosts = []

        main_url = f"{BASE_URL}?host=all"
        all_hosts.extend(get_all_pages(main_url))

        try:
            r = requests.get(main_url, auth=AUTH, headers=HEADERS, cookies=COOKIES, verify=False, timeout=20)
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                scraped_links = []
                
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    if "hostgroup=" in href and not href.startswith("?"):
                        hg_url = f"https://diskominfobki-nagios.cyberplus.net.id/nagios/cgi-bin/{href}"
                        
                        if hg_url not in scraped_links:
                            print(f"   -> Scraping Hostgroup: {href}")
                            all_hosts.extend(get_all_pages(hg_url))
                            scraped_links.append(hg_url)
                            time.sleep(0.3)
        except Exception as e:
            print(f"Error scraping hostgroups: {e}")

        unique = {}
        priority = {"DOWN": 0, "UNREACHABLE": 1, "PENDING": 2, "AKTIF": 3}
        
        for host, status, time_info in all_hosts:
            key = host.strip().upper()
            if key not in unique or priority.get(status, 99) < priority.get(unique[key][1], 99):
                unique[key] = (host, status, time_info)

        cleaned = list(unique.values())
        cleaned.sort(key=lambda x: (priority.get(x[1], 99), x[0].lower()))
        
        hosts_data = []
        for host, status, last_check in cleaned[:127]:
            # Convert status ke lowercase untuk logic frontend
            status_type = "up"
            if status == "DOWN" or status == "UNREACHABLE":
                status_type = "down"
            elif status == "PENDING":
                status_type = "warning"

            hosts_data.append({
                "host": host, "status": status, "status_type": status_type,
                "address": host, "device_type": "Nagios Host", "last_check": last_check
            })

        up = sum(1 for h in hosts_data if h["status"] == "AKTIF")
        down = sum(1 for h in hosts_data if h["status"] == "DOWN")
        unreachable = sum(1 for h in hosts_data if h["status"] == "UNREACHABLE")
        pending = sum(1 for h in hosts_data if h["status"] == "PENDING")
        
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Nagios: Berhasil mengambil {len(hosts_data)} host.")

        return {
            "hosts": hosts_data,
            "stats": {
                "total": len(hosts_data), "up": up, "down": down,
                "unreachable": unreachable, "pending": pending, "warning": 0,
                "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                "error": None
            }
        }

    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ Nagios Scraping Critical Error: {e}")
        return {
            "hosts": [],
            "stats": {
                "total": 0, "up": 0, "down": 0, "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'), "error": str(e)
            }
        }

# ==============================
# LIV MONITOR
# ==============================
def scrape_liv_integrated():
    all_data = []
    
    for map_file in LIV_MAPS:
        try:
            full_url = f"{LIV_URL}?map={map_file}&MapViewMode=Summary"
            resp = requests.get(full_url, auth=HTTPBasicAuth(LIV_USER, LIV_PASS), timeout=15)
            if resp.status_code != 200: continue

            soup = BeautifulSoup(resp.text, "html.parser")
            target_table = None
            
            for t in soup.find_all("table"):
                rows = t.find_all("tr")
                if len(rows) < 2: continue
                first_data = rows[1].find_all("td")
                if len(first_data) == 11:
                    target_table = t
                    break
            
            if not target_table: continue

            category_name = urllib.parse.unquote(map_file).replace(".wup", "").replace("UPP ", "").upper()
            
            rows = target_table.find_all("tr")[1:]
            for row in rows:
                cells = row.find_all("td")
                if len(cells) != 11: continue

                bgcolor = cells[0].get("bgcolor", "").lower()
                status = "DOWN" if bgcolor == "#ff7777" else "AKTIF" # Revisi Label
                status_type = "down" if status == "DOWN" else "up"
                
                nama_lokasi = cells[0].get_text(strip=True)
                tipe = cells[1].get_text(strip=True)
                
                all_data.append({
                    "display_name": nama_lokasi,
                    "host_name": nama_lokasi,
                    "address": category_name,
                    "device_type": tipe,
                    "status": status,
                    "status_type": status_type,
                    "last_check": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })
                
        except Exception as e:
            print(f"LIV Scraping Error ({map_file}): {e}")
            continue

    total = len(all_data)
    up = sum(1 for d in all_data if d['status'] == 'AKTIF')
    down = sum(1 for d in all_data if d['status'] == 'DOWN')
    
    return {
        "devices": all_data,
        "stats": {
            "total": total, "up": up, "down": down, "warning": 0,
            "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'), "error": None
        }
    }

# ==============================
# Mock Data (FALLBACK)
# ==============================
def generate_mock_wug():
    devices = []
    for i in range(1, 316):
        status_type = 'up'; status = 'AKTIF'
        if i % 50 == 0: status_type = 'down'; status = 'DOWN'
        elif i % 20 == 0: status_type = 'warning'; status = 'WARNING'
        devices.append({'display_name': f'WUG-Server-{i:03d}', 'host_name': f'wug-{i}.local',
                        'address': f'192.168.10.{i}', 'device_type': 'Server',
                        'status': status, 'status_type': status_type,
                        'last_check': (datetime.now()).strftime('%Y-%m-%d %H:%M:%S')})
    return devices

def generate_mock_nagios():
    hosts = []
    for i in range(1, 128):
        status_type = 'up'; status = 'AKTIF'
        if i % 30 == 0: status_type = 'down'; status = 'DOWN'
        elif i % 10 == 0: status_type = 'warning'; status = 'WARNING'
        hosts.append({'host': f'nagios-host-{i:03d}', 'status': status, 'status_type': status_type,
                        'address': f'10.10.20.{i}', 'device_type': 'Nagios Host',
                        'last_check': (datetime.now()).strftime('%Y-%m-%d %H:%M:%S')})
    return hosts

# ==============================
# KELAS MANAJEMEN STATE/CACHE GLOBAL
# ==============================
class MonitorState:
    def __init__(self):
        self.lock = threading.Lock()
        self.wug_data = {"devices": [], "stats": {"total": 0, "up": 0, "down": 0, "warning": 0, "error": None, "last_update": ""}}
        self.nagios_data = {"hosts": [], "stats": {"total": 0, "up": 0, "down": 0, "warning": 0, "error": None, "last_update": ""}}
        self.liv_data = {"devices": [], "stats": {"total": 0, "up": 0, "down": 0, "warning": 0, "error": None, "last_update": ""}}

    def update_wug(self, devices, stats):
        with self.lock:
            self.wug_data['devices'] = devices
            self.wug_data['stats'] = stats

    def update_nagios(self, hosts, stats):
        with self.lock:
            self.nagios_data['hosts'] = hosts
            self.nagios_data['stats'] = stats

    def update_liv(self, devices, stats): 
        with self.lock:
            self.liv_data['devices'] = devices
            self.liv_data['stats'] = stats
            
    def get_data(self):
        with self.lock:
            return self.wug_data.copy(), self.nagios_data.copy(), self.liv_data.copy()

# ==============================
# Flask App
# ==============================
app = Flask(__name__)
app.config['SECRET_KEY'] = 'diskominfo-integrated-2025' # Penting untuk session Login
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")
state_manager = MonitorState()
wug_monitor = WhatsUpMonitor()

# [INSERT] Decorator untuk cek login
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- BACKGROUND TASKS ---

def background_wug_task():
    print(f"WUG Background Task Started (Mock: {MOCK_MODE})")
    while True:
        try:
            if MOCK_MODE:
                devices = generate_mock_wug()
                stats = {
                    "total": len(devices),
                    "up": sum(1 for d in devices if d['status_type'] == 'up'),
                    "down": sum(1 for d in devices if d['status_type'] == 'down'),
                    "warning": sum(1 for d in devices if d['status_type'] == 'warning'),
                    "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'), "error": None
                }
            else:
                devices = wug_monitor.fetch_devices()
                stats = wug_monitor.stats.copy()

            state_manager.update_wug(devices, stats)
            emit_combined()
        except Exception as e:
            print(f"[WUG BG ERROR] {e}")
        time.sleep(WUG_REFRESH_INTERVAL)

def background_nagios_task():
    print(f"Nagios Background Task Started (Mock: {MOCK_MODE})")
    while True:
        try:
            if MOCK_MODE:
                hosts = generate_mock_nagios()
                stats = {
                    "total": len(hosts),
                    "up": sum(1 for h in hosts if h['status'] == 'AKTIF'),
                    "down": sum(1 for h in hosts if h['status'] == 'DOWN'),
                    "warning": sum(1 for h in hosts if h['status'] == 'WARNING'),
                    "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S'), "error": None
                }
            else:
                data = scrape_nagios()
                hosts = data['hosts']
                stats = data['stats']

            state_manager.update_nagios(hosts, stats)
            emit_combined()
        except Exception as e:
            print(f"[NAGIOS BG ERROR] {e}")
        time.sleep(NAGIOS_REFRESH_INTERVAL)

def background_liv_task():
    print(f"LIV Background Task Started (Mock: {MOCK_MODE})")
    while True:
        try:
            if MOCK_MODE:
                devices = [] 
                stats = {"total":0, "up":0, "down":0, "warning":0, "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            else:
                data = scrape_liv_integrated()
                devices = data['devices']
                stats = data['stats']

            state_manager.update_liv(devices, stats)
            emit_combined()
        except Exception as e:
            print(f"[LIV BG ERROR] {e}")
        time.sleep(LIV_REFRESH_INTERVAL)

def emit_combined():
    wug_data, nagios_data, liv_data = state_manager.get_data()
    
    w_stats = wug_data.get("stats", {})
    n_stats = nagios_data.get("stats", {})
    l_stats = liv_data.get("stats", {})
    
    combined_stats = {
        "total": w_stats.get("total", 0) + n_stats.get("total", 0) + l_stats.get("total", 0),
        "up": w_stats.get("up", 0) + n_stats.get("up", 0) + l_stats.get("up", 0),
        "down": w_stats.get("down", 0) + n_stats.get("down", 0) + l_stats.get("down", 0),
        "warning": w_stats.get("warning", 0) + n_stats.get("warning", 0) + l_stats.get("warning", 0),
        "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    payload = {
        "wug": wug_data,
        "nagios": nagios_data,
        "liv": liv_data,
        "combined": combined_stats,
        "timestamp": combined_stats["last_update"]
    }
    
    try:
        socketio.emit("update", payload)
    except Exception as e:
        print(f"[EMIT ERROR] {e}")

# --- ROUTES ---

# [INSERT] Route Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if USERS.get(username) == password:
            session['user'] = username
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error="Username atau Password salah")
    return render_template('login.html')

# [INSERT] Route Logout
@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required # Diproteksi
def index():
    return render_template('dashboard.html')

@app.route('/api/data')
@login_required # Diproteksi
def api_data():
    wug_data, nagios_data, liv_data = state_manager.get_data()
    w_stats = wug_data.get("stats", {})
    n_stats = nagios_data.get("stats", {})
    l_stats = liv_data.get("stats", {})
    
    combined_stats = {
        "total": w_stats.get("total", 0) + n_stats.get("total", 0) + l_stats.get("total", 0),
        "up": w_stats.get("up", 0) + n_stats.get("up", 0) + l_stats.get("up", 0),
        "down": w_stats.get("down", 0) + n_stats.get("down", 0) + l_stats.get("down", 0),
        "warning": w_stats.get("warning", 0) + n_stats.get("warning", 0) + l_stats.get("warning", 0),
        "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    return jsonify({
        "wug": wug_data,
        "nagios": nagios_data,
        "liv": liv_data,
        "combined": combined_stats
    })

@socketio.on("connect")
def on_connect():
    emit_combined()

def ensure_templates():
    os.makedirs("templates", exist_ok=True)

if __name__ == '__main__':
    ensure_templates()
    print("\n" + "="*70)
    print("INTEGRATED DASHBOARD: WUG + NAGIOS + LIV (WITH LOGIN)")
    print("="*70)
    print(f"• WUG URL: {WUG_BASE_URL}")
    print(f"• Nagios URL: {NAGIOS_URL}")
    print(f"• LIV URL: {LIV_URL}")
    print(f"• MOCK MODE: {'ON' if MOCK_MODE else 'OFF'}")
    print("• Dashboard: http://127.0.0.1:5000")
    print("="*70 + "\n")

    socketio.start_background_task(target=background_wug_task)
    socketio.start_background_task(target=background_nagios_task)
    socketio.start_background_task(target=background_liv_task)
    
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, use_reloader=False)