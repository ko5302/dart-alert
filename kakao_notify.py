# kakao_notify.py
# -----------------------------------------------------------------------------
# 카카오톡 "나에게 보내기" 알림 모듈. 다른 파일(Dart_Watch_Thread.py,
# watchdog_heartbeat.py 등)에서 아래처럼 그냥 가져다 쓰면 된다:
#
#   from kakao_notify import send_kakao_message
#   send_kakao_message("보유중인 삼성전자에 유상증자 공시 떴어요!")
#
# ============================= 최초 1회 설정 방법 =============================
# 1) 이 파일 맨 아래 REST_API_KEY 자리에, 카카오 개발자 사이트에서 발급받은
#    REST API 키를 넣는다.
# 2) 터미널(cmd)에서 다음 명령으로 이 파일을 "직접" 실행한다.
#       python kakao_notify.py
#    실행하면 인증 코드를 물어보는데, 안내받은 방법대로 브라우저에서 받은
#    "code=" 뒤의 값을 붙여넣으면 된다.
# 3) 성공하면 data/kakao_token.json 파일이 생기고, 카톡으로 테스트 메시지가 온다.
# 4) 그 다음부터는 다른 스크립트에서 send_kakao_message()만 호출하면 끝.
#    (액세스 토큰이 6시간마다 만료되는데, 이 파일이 알아서 자동으로 갱신한다)
# -----------------------------------------------------------------------------

import os
import json
import requests

REST_API_KEY = os.environ.get('KAKAO_REST_API_KEY', "여기에_발급받은_REST_API_키를_넣으세요")
CLIENT_SECRET = os.environ.get('KAKAO_CLIENT_SECRET', "")            # [선택] "카카오 로그인 > 보안/고급"에서 Client Secret을 켜두셨다면 여기에 값 입력, 안 켜셨으면 빈 문자열로 두세요
REDIRECT_URI = "https://localhost:5000"
TOKEN_PATH = os.path.join('data', 'kakao_token.json')


def _load_tokens():
    if not os.path.exists(TOKEN_PATH):
        return None
    try:
        with open(TOKEN_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _save_tokens(tokens):
    os.makedirs('data', exist_ok=True)
    with open(TOKEN_PATH, 'w', encoding='utf-8') as f:
        json.dump(tokens, f, ensure_ascii=False, indent=2)


def issue_token_with_auth_code(auth_code):
    # [최초 1회만 사용] 브라우저에서 받은 인증코드를 access_token/refresh_token으로 교환한다.
    url = "https://kauth.kakao.com/oauth/token"
    data = {
        "grant_type": "authorization_code",
        "client_id": REST_API_KEY,
        "redirect_uri": REDIRECT_URI,
        "code": auth_code,
    }
    if CLIENT_SECRET:
        data["client_secret"] = CLIENT_SECRET
    resp = requests.post(url, data=data, timeout=5)
    result = resp.json()

    if "access_token" not in result:
        print("토큰 발급 실패:", result)
        return False

    _save_tokens(result)
    print("토큰 발급 성공! data/kakao_token.json 에 저장했습니다.")
    return True


def _refresh_access_token(tokens):
    url = "https://kauth.kakao.com/oauth/token"
    data = {
        "grant_type": "refresh_token",
        "client_id": REST_API_KEY,
        "refresh_token": tokens["refresh_token"],
    }
    if CLIENT_SECRET:
        data["client_secret"] = CLIENT_SECRET
    resp = requests.post(url, data=data, timeout=5)
    result = resp.json()

    if "access_token" not in result:
        print("토큰 갱신 실패:", result)
        return None

    tokens["access_token"] = result["access_token"]
    if "refresh_token" in result:                                  # 카카오가 리프레시 토큰도 새로 줄 때가 있음 - 그럴 땐 같이 갱신
        tokens["refresh_token"] = result["refresh_token"]
    _save_tokens(tokens)
    return tokens


def send_kakao_message(text, link_url=None):
    """
    이 함수 하나만 다른 파일에서 가져다 쓰면 된다.
    link_url을 넘기면, 카톡 메시지에 "자세히 보기" 버튼이 생기고 눌렀을 때 그 주소로 이동한다.
    액세스 토큰 만료(-401) 시 자동으로 리프레시 토큰으로 갱신 후 재시도한다.
    실패해도 예외를 던지지 않고 조용히 False를 반환한다 (알림 실패가 매매 프로그램을 멈추면 안 되니까).
    """
    tokens = _load_tokens()
    if tokens is None:
        print("[kakao_notify] 토큰이 없습니다. 먼저 'python kakao_notify.py'로 최초 설정을 진행하세요.")
        return False

    url = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
    _url = link_url or "https://developers.kakao.com"
    template_object = {
        "object_type": "text",
        "text": text[:200],                                          # 카카오 텍스트 메시지는 최대 200자
        "link": {
            "web_url": _url,
            "mobile_web_url": _url,
        },
    }
    if link_url:
        template_object["button_title"] = "자세히 보기"
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    data = {"template_object": json.dumps(template_object, ensure_ascii=False)}

    try:
        resp = requests.post(url, headers=headers, data=data, timeout=5)

        if resp.status_code == 401:                                   # 액세스 토큰 만료 - 리프레시 후 한 번만 재시도
            tokens = _refresh_access_token(tokens)
            if tokens is None:
                return False
            headers = {"Authorization": "Bearer " + tokens["access_token"]}
            resp = requests.post(url, headers=headers, data=data, timeout=5)

        return resp.status_code == 200
    except Exception as e:
        print("[kakao_notify] 발송 실패:", e)
        return False


if __name__ == '__main__':
    # 이 파일을 터미널에서 직접 실행했을 때만 동작하는 최초 설정용 코드
    print("브라우저에서 아래 주소로 접속해서, 인증 후 리다이렉트된 주소창 URL에서")
    print("'code=' 뒤에 있는 값을 복사해오세요.\n")
    print("https://kauth.kakao.com/oauth/authorize?client_id=" + REST_API_KEY +
          "&redirect_uri=" + REDIRECT_URI + "&response_type=code\n")

    auth_code = input("복사한 code 값을 여기에 붙여넣고 Enter: ").strip()
    if issue_token_with_auth_code(auth_code):
        send_kakao_message("카카오톡 알림 연동 테스트 성공! 이제 자동매매 알림을 받을 수 있어요.")
