# dart_rights_offering_alert.py
# -----------------------------------------------------------------------------
# [유무상증자 개인투자용 알림 - 자동매매 시스템과 완전히 별개]
#
# 이 스크립트는 AutoTrading Master(main.py)와 아무 상관이 없다.
# Auto_Buy_Thread.py, Dart_Watch_Thread.py(회피필터) 어디에도 연결되어 있지 않고,
# Prohibit_Buy_List 같은 자동매매 리스트도 전혀 건드리지 않는다.
#
# 하는 일은 딱 하나: DART에서 "유상증자결정" 또는 "무상증자결정" 공시가 새로 뜨면
# 카카오톡으로 알림만 보낸다. 유무상증자 권리매도 투자를 개인적으로 하실 때
# 참고하시라고 만든, 완전히 독립된 알림 도구다.
#
# ============================= 사용법 =============================
# 1) 이 파일과 kakao_notify.py를 같은 폴더(Trading System)에 둔다.
#    (kakao_notify.py는 이미 설정 끝난 그 파일을 그대로 재사용한다 - 새로 설정할 필요 없음)
# 2) data/dart_api_key.txt에 DART API 키가 이미 있어야 한다 (Dart_Watch_Thread.py와 공용).
# 3) AutoTrading Master를 켜든 안 켜든 상관없이, 별도의 터미널 창을 하나 열고
#       python dart_rights_offering_alert.py
#    실행해서 그 창을 그대로 켜두면 된다.
# -----------------------------------------------------------------------------

import os
import sys
import time
import traceback
from datetime import datetime

import requests
from kakao_notify import send_kakao_message

CHECK_INTERVAL_SEC = 180                                             # (로컬에서 계속 켜둘 때만 쓰임) 3분마다 조회

TARGET_KEYWORDS = {
    "유상증자결정": "유상증자 결정",
    "무상증자결정": "무상증자 결정",
    "발행가액":     "발행가액 확정/정정 공지",
    "신주발행가액":  "신주발행가액 확정/정정 공지",
    "신주배정기준일": "신주배정기준일 공지",
}

SEEN_PATH = os.path.join('data', 'dart_rights_offering_seen_today.txt')


def load_api_key():
    # [추가] GitHub Actions에서는 환경변수(DART_API_KEY, Secrets로 주입)를 우선 사용하고,
    # 로컬 PC에서는 기존대로 data/dart_api_key.txt 파일을 사용한다.
    env_key = os.environ.get('DART_API_KEY')
    if env_key:
        return env_key

    path = os.path.join('data', 'dart_api_key.txt')
    if not os.path.exists(path):
        print("data/dart_api_key.txt 를 찾을 수 없습니다. DART API 키를 먼저 저장해두세요.")
        return None
    with open(path, 'r', encoding='utf-8') as f:
        return f.readline().strip()


def load_seen():
    today_str = datetime.now().strftime('%Y%m%d')
    if not os.path.exists(SEEN_PATH):
        return set()
    try:
        with open(SEEN_PATH, 'r', encoding='utf-8') as f:
            lines = [l.strip() for l in f.readlines() if l.strip()]
        if lines and lines[0] == today_str:
            return set(lines[1:])
        return set()                                                  # 날짜가 바뀌었으면 초기화
    except Exception:
        return set()


def save_seen(seen_set):
    os.makedirs('data', exist_ok=True)
    with open(SEEN_PATH, 'w', encoding='utf-8') as f:
        f.write(datetime.now().strftime('%Y%m%d') + '\n')
        for rcept_no in seen_set:
            f.write(rcept_no + '\n')


def check_once(api_key, seen):
    today_str = datetime.now().strftime('%Y%m%d')
    params = {
        'crtfc_key': api_key,
        'bgn_de': today_str,
        'end_de': today_str,
        'page_no': 1,
        'page_count': 100,
        'sort': 'date',
        'sort_mth': 'desc',
    }
    resp = requests.get('https://opendart.fss.or.kr/api/list.json', params=params, timeout=5)
    data = resp.json()

    if data.get('status') not in ('000', '013'):                      # 013은 "데이터 없음" - 정상
        print(f"[{datetime.now().strftime('%H:%M:%S')}] DART 조회 실패: {data.get('status')} {data.get('message')}")
        return seen
    if data.get('status') == '013':
        return seen

    new_seen = False
    for item in data.get('list', []):
        rcept_no = item.get('rcept_no', '')
        report_nm = item.get('report_nm', '')
        stock_code = (item.get('stock_code') or '').strip()
        corp_name = item.get('corp_name', '')

        if not rcept_no or rcept_no in seen or not stock_code:
            continue

        for keyword, label in TARGET_KEYWORDS.items():
            if keyword in report_nm:
                seen.add(rcept_no)
                new_seen = True
                msg = f"[{label}] {corp_name}({stock_code}) - {report_nm}"
                dart_url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"          # DART 원문 공시 페이지
                print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")
                send_kakao_message(msg, link_url=dart_url)
                break

    if new_seen:
        save_seen(seen)
    return seen


def main():
    api_key = load_api_key()
    if not api_key:
        return

    seen = load_seen()
    once_mode = '--once' in sys.argv                                  # [추가] GitHub Actions용: 1회만 체크하고 종료

    if once_mode:
        try:
            check_once(api_key, seen)
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 오류: {e}")
            traceback.print_exc()
        return

    print("유무상증자 공시 알림을 시작합니다. (Ctrl+C로 종료)")
    while True:
        try:
            seen = check_once(api_key, seen)
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 오류(무시하고 계속): {e}")
            traceback.print_exc()
        time.sleep(CHECK_INTERVAL_SEC)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("알림을 종료합니다.")
