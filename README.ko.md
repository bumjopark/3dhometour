# Roomtour

[English](README.md)

Roomtour는 아파트 평면도와 집 소개 영상으로 브라우저에서 걸어 다닐 수 있는 3D 집을 만듭니다. 방을 골라 들어가 주변을 둘러보거나, 집이 지어진 과정을 다시 볼 수 있습니다.

체험 사이트(둘러보기 전용): https://hometour.coco-ai.shop/

| 집 짓기 다시 보기 · 1분 28초 | 집 안 걷기 · 52초 |
| --- | --- |
| [![짓기 과정에서 방 이름이 표시된 평면도](demo-media/build.webp)](demo-media/build.mp4) | [![창을 바라본 거실](demo-media/walk.webp)](demo-media/walk.mp4) |

그림을 누르면 전체 영상(mp4) 페이지가 열리고, View raw로 받을 수 있습니다.

## 적용 범위와 한계

84㎡ 안팎의 한국 아파트 평면도를 대상으로 합니다. 치수는 추정값이고 가구는 배치 예시입니다. 창밖에는 같은 단지의 다른 곳에서 찍은 장면이나 예시 풍경이 보일 수 있습니다.

## 필요한 것

리눅스를 사용합니다. 윈도우에서는 WSL2를 이용하세요. venv를 지원하는 Python을 설치하고 터미널의 PATH에서 Node.js와 npm을 실행할 수 있도록 준비하세요. 앱을 실행하는 컴퓨터에서는 Python 3.12.3으로 확인했습니다. Node.js 버전은 [.nvmrc](.nvmrc)의 24.22.1과 정확히 같아야 합니다. 투어를 보려면 WebGL을 지원하는 브라우저가 필요합니다.

직접 집을 지으려면 OpenAI API 키와 GPU 작업 환경도 필요합니다. 같은 컴퓨터의 GPU를 쓰거나 SSH로 연결할 수 있습니다. GPU 환경은 Python 3.10에서 확인했고, 로컬 GPU로 짓기는 NVIDIA에서 확인했습니다.

## 빠른 시작

프로젝트 최상위 폴더에서 의존성을 설치하고 뷰어를 빌드한 뒤 로컬 앱을 시작하세요. 실린 집을 둘러보는 데는 API 키나 GPU 작업 환경이 필요하지 않습니다.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
scripts/with-node.sh npm --prefix viewer ci
scripts/with-node.sh npm --prefix viewer run build
scripts/with-node.sh .venv/bin/python scripts/roomtour.py app
```

터미널에 표시된 주소를 여세요. 실린 집 9채는 모두 도면과 집 소개 영상으로 자동 생성했습니다. 사람이 배치를 따로 손보는 단계는 없습니다. **한국어** 또는 **English**를 고르고 원하는 집 카드에서 **투어 열기**를 누르세요. 둘러보는 동안 터미널을 열어 두고, 다 봤으면 그 터미널에서 Ctrl+C를 눌러 종료하세요.

## 집 짓기

프로젝트 최상위 폴더에서 예시 설정을 복사해 개인 설정 파일을 만드세요.

```sh
cp -n .env.example .env
```

계속하기 전에 `.env`를 채우세요. 설정 항목은 [.env.example](.env.example)에서도 확인할 수 있습니다.

| 설정 | 입력할 값 |
|---|---|
| `ROOMTOUR_GPU_MODE` | `local` 또는 `ssh`를 선택합니다. |
| `ROOMTOUR_GPU_ROOT`, `ROOMTOUR_GPU_PYTHON`, `ROOMTOUR_GPU_DEVICES` | GPU 컴퓨터의 작업 폴더와 가상 환경 Python의 절대 경로를 넣습니다. 새 환경의 Python 경로는 `bin/python`으로 끝나야 합니다. 사용할 GPU 장치 번호도 적으세요. |
| `ROOMTOUR_GPU_SSH_HOST`, `ROOMTOUR_GPU_SSH_CONFIG` | SSH 방식이면 대화형 입력 없이 접속할 수 있는 호스트 별칭을 적습니다. SSH 설정 파일은 선택 사항입니다. |
| `OPENAI_API_KEY`, `ROOMTOUR_OPENAI_BASE_URL`, `ROOMTOUR_MONTHLY_BUDGET_USD` | 키를 입력합니다. 필요하면 API 주소를 바꿀 수 있습니다. 월 모델 예산 기본값은 20달러입니다. |
| `ROOMTOUR_CPUS`, `ROOMTOUR_NICE` | 집을 지을 때 사용할 CPU와 작업 우선순위를 선택할 수 있습니다. |
| `ROOMTOUR_WORK_DIR`, `ROOMTOUR_USAGE_LEDGER`, `ROOMTOUR_WINDOW_VIDEO_DIR` | 작업 폴더, 사용 장부, 창밖 영상의 위치를 바꿀 수 있습니다. 프로젝트 안의 비공개 경로를 사용하세요. |

GPU 환경과 모델 가중치를 준비한 뒤 설정을 검사하세요. 검사를 통과하면 집을 지을 수 있습니다.

```sh
.venv/bin/python scripts/roomtour.py gpu-setup --base-python python3.10
scripts/with-node.sh .venv/bin/python scripts/roomtour.py check
```

셸 변수 `PLAN`에는 도면 이미지 경로, `VIDEO`에는 내 영상 파일 경로나 YouTube 주소, `TITLE`에는 집 이름을 넣으세요. 아래 명령이 끝나면 마지막 출력에서 결과 폴더를 확인할 수 있습니다.

```sh
scripts/with-node.sh .venv/bin/python scripts/roomtour.py build --plan "$PLAN" --video "$VIDEO" --title "$TITLE"
```

다른 터미널에서 진행 상황을 보려면 `BUILD_ID`에 짓고 있는 집의 ID를 넣고 실행하세요.

```sh
.venv/bin/python scripts/roomtour.py live --id "$BUILD_ID"
```

브라우저에서 지으려면 빠른 시작과 같은 명령으로 앱을 여세요. **새 집 짓기**에서 집 이름을 입력하고 도면을 올리세요. **내 영상 파일**을 골라 영상을 올리거나 YouTube 주소를 입력할 수 있습니다. **짓기 시작**을 누르면 진행 과정을 볼 수 있고, 완성된 투어는 **내가 지은 집**에 나타납니다.

## 시간과 비용

아래는 각 입력에서 실제로 측정한 시간과 GPT 비용입니다.

| 실행 | 관측 결과 |
|---|---|
| 처음 보는 집 5채, 집마다 첫 실행 | 5채 모두 지어졌고 2채가 모든 목표를 충족했습니다. 집당 23–88분, 0.29–1.31달러가 들었습니다. |
| 잠실을 명령줄로 두 번 지음 | 23.6–25.7분, 0.41–0.43달러, 방 12/12개입니다. |
| 잠실을 브라우저에 영상 파일을 올려 한 번 지음 | 35.2분, 0.448달러가 들었습니다. |
| GPU 환경을 한 번 새로 설치 | 설치에 42분이 걸렸고 실행을 마쳤을 때 작업 폴더가 차지한 용량은 8.36GB였습니다. |

## 시험

빠른 시작을 마친 뒤 앱을 끄고 프로젝트 최상위 폴더에서 실행하세요. Python과 뷰어 시험을 돌리고 실린 집과 자료 파일을 검증합니다.

```sh
.venv/bin/python -m pip install -r requirements-test.txt
scripts/with-node.sh .venv/bin/python -m playwright install chromium
scripts/with-node.sh .venv/bin/python -m unittest discover -s tests
scripts/with-node.sh npm --prefix viewer test
scripts/with-node.sh npm --prefix viewer run validate
```

## 이용 조건

코드에는 MIT 라이선스가 적용됩니다. 실린 집 자료에는 출처별로 별도의 이용 조건이 적용됩니다. 저장소에는 원본 영상 파일이 들어 있지 않습니다. 직접 넣는 도면과 영상을 사용할 권리는 사용자가 확인해야 합니다. [코드 라이선스](LICENSE) · [외부 자료 이용 조건](THIRD-PARTY.md)
