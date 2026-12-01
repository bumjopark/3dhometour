# 출처와 이용 조건 / Third-party sources and terms

Roomtour 기여자가 작성한 코드에는 루트의 [MIT 라이선스](LICENSE)가 적용된다. 아래 표는 설치하는 의존성, 설치 중 내려받는 가중치, 함께 싣는 자산의 이용 조건을 각각 기록한다.

## 브라우저 코드와 도구 / Browser code and tools

| 패키지 / Package | 버전 / Version | 라이선스 / License | 쓰는 곳 / Use | 원본 / Source |
|---|---|---|---|---|
| three | 0.180.0 | MIT | 3D 장면, 입력, glTF와 HDR 로더 | [three.js](https://github.com/mrdoob/three.js/tree/r180) |
| @sparkjsdev/spark | 2.3.1 | MIT | Gaussian splat 표시와 복호화 | [Spark](https://github.com/sparkjsdev/spark) |
| fflate | 0.8.2 | MIT | Spark 배포 파일 안의 압축 해제 코드 | [배포 원본](https://unpkg.com/fflate@0.8.2/esm/browser.js) · [고지](https://unpkg.com/fflate@0.8.2/LICENSE) |
| fflate | 0.8.3 | MIT | 이 프로젝트의 패키지 잠금 파일이 설치하는 버전 | [fflate](https://github.com/101arrowz/fflate) |
| esbuild | 0.28.2 | MIT | 뷰어 빌드 | [esbuild](https://github.com/evanw/esbuild) |
| @esbuild/linux-x64 | 0.28.2 | MIT | Linux x64 빌드 실행 파일 | [esbuild](https://github.com/evanw/esbuild) |
| playwright | 1.58.2 | Apache-2.0 | 브라우저 시험 | [Playwright](https://github.com/microsoft/playwright) |
| playwright-core | 1.58.2 | Apache-2.0 | 시험용 브라우저 제어 | [Playwright](https://github.com/microsoft/playwright) |

설치 패키지의 버전과 라이선스는 각각의 npm 메타데이터를 확인했다. Spark의 배포 소스 맵에 내장된 fflate 코드는 0.8.2 원본과 바이트가 일치한다. 브라우저 묶음의 MIT 고지는 three.js authors (2010–2025), WORLD LABS TECHNOLOGIES, INC. (2025), Arjun Barrett (2023, 내장 fflate)에 각각 적용된다. 세 라이브러리의 허가 조건과 보증 부인은 위 원본의 MIT 전문을 따른다. [three](https://github.com/mrdoob/three.js/blob/r180/LICENSE) · [Spark](https://github.com/sparkjsdev/spark/blob/main/LICENSE) · [fflate](https://unpkg.com/fflate@0.8.2/LICENSE)

## 파이썬 패키지 / Python packages

| 패키지 / Package | 버전 / Version | 라이선스 / License | 쓰는 곳 / Use | 원본 / Source |
|---|---|---|---|---|
| httpx | 0.28.1 | BSD-3-Clause | HTTP 클라이언트 | [HTTPX](https://github.com/encode/httpx) |
| imageio-ffmpeg | 0.6.0 | BSD-2-Clause (Python wrapper) | 영상 프레임 읽기·쓰기, GPU 쪽 영상 읽기 | [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) |
| jsonschema | 4.10.3 | MIT | 입력과 결과의 JSON 스키마 검증 | [jsonschema](https://github.com/python-jsonschema/jsonschema) |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 배열·기하 계산 | [NumPy](https://github.com/numpy/numpy) |
| numpy | 1.26.4 | BSD-3-Clause, 배포물 구성품별 추가 고지 | GPU 작업의 배열 계산 | [버전 메타데이터](https://pypi.org/pypi/numpy/1.26.4/json) |
| opencv-python-headless | 4.10.0.84 | Apache-2.0 (OpenCV), MIT (패키징) | 도면·영상 처리, GPU 쪽 프레임 변환 | [OpenCV wheels](https://github.com/opencv/opencv-python#licensing) |
| pillow | 13.0.0 | MIT-CMU | 도면과 이미지 자르기·변환 | [Pillow](https://github.com/python-pillow/Pillow) |
| pillow | 11.3.0 | MIT-CMU | GPU 쪽 이미지 처리 | [버전 메타데이터](https://pypi.org/pypi/pillow/11.3.0/json) |
| scipy | 1.15.3 | BSD-3-Clause, 배포물 구성품별 추가 고지 | 공간·수치 계산 | [SciPy](https://github.com/scipy/scipy) |
| yt-dlp | 2026.8.19 | Unlicense (Python distribution) | 사용자가 준 영상 URL 읽기 | [yt-dlp](https://github.com/yt-dlp/yt-dlp#licensing) |
| easyocr | 1.7.2 | Apache-2.0 | 도면 글자 찾기·읽기 | [버전 메타데이터](https://pypi.org/pypi/easyocr/1.7.2/json) |
| safetensors | 0.6.2 | Apache-2.0 | 캐시한 가중치 읽기 | [버전 메타데이터](https://pypi.org/pypi/safetensors/0.6.2/json) · [라이선스](https://github.com/huggingface/safetensors/blob/v0.6.2/LICENSE) |
| torch | 2.4.0+cu124 | BSD-3-Clause, 구성품별 추가 고지 | GPU 추론 | [CUDA wheel 목록](https://download.pytorch.org/whl/cu124/torch/) · [v2.4.0 라이선스](https://github.com/pytorch/pytorch/blob/v2.4.0/LICENSE) |
| torchvision | 0.19.0+cu124 | BSD-3-Clause | 사람 찾기와 영상 변환 | [CUDA wheel 목록](https://download.pytorch.org/whl/cu124/torchvision/) · [v0.19.0 라이선스](https://github.com/pytorch/vision/blob/v0.19.0/LICENSE) |
| transformers | 4.57.1 | Apache-2.0 | 장면 분할 모델 읽기 | [버전 메타데이터](https://pypi.org/pypi/transformers/4.57.1/json) |
| playwright | 1.64.0 | Apache-2.0 | Python 브라우저 시험 | [Python Playwright](https://github.com/microsoft/playwright-python) |

설치된 버전은 배포 메타데이터에서 읽었다. 이 환경에 없는 버전은 PyPI의 해당 릴리스를 확인했다. CUDA 빌드는 PyPI에 해당 버전 항목이 없어 공식 wheel 목록에서 빌드를 확인하고 일치하는 태그의 라이선스를 읽었다. wheel에 포함된 다른 소프트웨어의 고지는 각 배포물에 들어 있다.

이 소스 배포에는 FFmpeg 바이너리나 wheel이 없다. 이 환경에서 imageio-ffmpeg가 설치한 실행 파일은 `ffmpeg -L` 기준 GPL-3.0-or-later이며 libx264를 사용한다. 해당 실행 파일을 별도 배포할 때는 그 빌드의 조건을 확인한다. [FFmpeg 법적 고지](https://ffmpeg.org/legal.html) · [imageio-ffmpeg 배포 설명](https://github.com/imageio/imageio-ffmpeg#installation)

## 가중치와 서비스 / Model weights and service

`roomtour.py gpu-setup`이 설치할 때 아래 5개 가중치를 원 제작처에서 받는다. 소스 배포에 가중치 파일은 포함되지 않는다. GPT API는 사용자가 제공한 키로 호출하는 외부 서비스다.

| 가중치·서비스 / Weight or service | 이용 조건 / Terms | 쓰는 곳 / Use | 모델 카드·원본 / Card or upstream |
|---|---|---|---|
| craft_mlt_25k | 가중치 별도 허가 확인 못 함. 원 CRAFT 저장소 MIT, EasyOCR 코드 Apache-2.0 | 글자 영역 검출 | [Model Hub](https://www.jaided.ai/easyocr/modelhub/) · [CRAFT 고지](https://github.com/clovaai/CRAFT-pytorch#license) |
| korean_g2 | 가중치 별도 허가 확인 못 함. EasyOCR 코드 Apache-2.0 | 한글 OCR | [Model Hub](https://www.jaided.ai/easyocr/modelhub/) · [저장소 고지](https://github.com/JaidedAI/EasyOCR/blob/v1.7.2/LICENSE) |
| english_g2 | 가중치 별도 허가 확인 못 함. EasyOCR 코드 Apache-2.0 | 영문 OCR | [Model Hub](https://www.jaided.ai/easyocr/modelhub/) · [저장소 고지](https://github.com/JaidedAI/EasyOCR/blob/v1.7.2/LICENSE) |
| openmmlab/upernet-convnext-tiny | MIT (고정 리비전 모델 카드) | 창밖 장면 분할 | [모델 카드](https://huggingface.co/openmmlab/upernet-convnext-tiny/blob/876ffc56b819a829448f7e81e9f8606deef6fb65/README.md) |
| SSDLite320 MobileNet V3 Large COCO_V1 | 가중치 별도 허가 확인 못 함. torchvision은 학습 데이터에 따른 별도 조건 가능성을 명시 | 사람 검출 | [COCO_V1](https://docs.pytorch.org/vision/0.19/models/generated/torchvision.models.detection.ssdlite320_mobilenet_v3_large.html) · [가중치 고지](https://docs.pytorch.org/vision/0.19/models.html) |
| GPT API | OpenAI Services Agreement 등 사용자 계정에 적용되는 계약 | 도면·영상 판독 서비스 | [OpenAI Services Agreement](https://openai.com/policies/services-agreement/) |

## 시각 자산 / Visual assets

| 자산 / Asset | 이용 조건 / Terms | 포함 범위 / Included material | 출처 / Source |
|---|---|---|---|
| marble_01, white_plaster_02, wood_floor | CC0-1.0 | 실내 재질 3종의 색·법선·거칠기 WebP 9장 | [Marble 01](https://polyhaven.com/a/marble_01) · [White Plaster 02](https://polyhaven.com/a/white_plaster_02) · [Wood Floor](https://polyhaven.com/a/wood_floor) · [라이선스](https://polyhaven.com/license) |
| Urban Street 03 | CC0-1.0 | 1K HDR 환경 조명·예시 파노라마 | [Poly Haven](https://polyhaven.com/a/urban_street_03) · [라이선스](https://polyhaven.com/license) |
| Furniture Kit | CC0-1.0 | bedDouble, bedSingle, bookcaseClosedDoors, cabinetTelevisionDoors, chairCushion, loungeSofa, table, televisionModern (GLB) | [Kenney](https://kenney.nl/assets/furniture-kit) |
| 절차형 가구·표면·아파트 모형 | CC0-1.0 | 프로젝트 자체 가구, Canvas 표면과 외부 아파트 형상 | 프로젝트의 furnishings, look, apartment-study 자산 고지 |
| 맑은 하늘 | 프로젝트 설정·셰이더 | 두 색 사이의 그라데이션. 참조 장면에서 색을 골랐으며 별도 하늘 사진 파일은 없음 | clear-sky-settings 설정 |
| 도면 그림 | 재배포 허가 확인 못 함 | 다시 보기 도면 9장, 시험 입력에 포함된 도면 2장 | 아래 집별 도면 |
| 거실·방 사진과 증거 그림 | 재배포 허가 확인 못 함 | 관측 마스크 1장 | 아래 집별 도면·영상 |
| 창밖 사진·마스크 | 재배포 허가 확인 못 함 | HDR 외 창밖 참조 사진 1장 | 아래 집별 창밖, 과거 빌드의 참조 영상 |
| 집 카드와 앱 소개 그림 | 묘사한 원자료 재배포 허가 확인 못 함 | 공개 목록의 집 카드 9장, 입력·짓기·걷기 앱 이미지 3장 | Roomtour 화면 및 아래 집별 원자료 |
| 글꼴 | 배포 파일 없음 | 브라우저와 운영체제의 글꼴을 사용 | 앱·뷰어 스타일시트 |

## 집 자료 / Home sources

이 자료는 MIT에 들지 않고 권리는 원래 주인에게 있다. These materials are outside the MIT license and belong to their respective rights holders.

집 ID는 배포 목록 순서다. 창밖 열에는 이 빌드에 실제로 포함된 사진·비교 선택지에 해당하는 주소를 적었다. ‘기록 없음’은 해당 집에 연결된 개별 사진 주소가 없다는 뜻이다. 도면의 CC 표시는 출처 게시물이 지정한 조건이다. 게시자에게 포함된 도면까지 재허가할 권리가 있는지는 별도 확인이 필요하다. CC BY-NC-ND 4.0은 상업적 이용과 변경물 공유를 제한한다. YouTube의 임베드 허용은 서비스 밖에서 영상이나 캡처를 복제·배포하는 허가를 보장하지 않는다. [CC BY-NC-ND](https://creativecommons.org/licenses/by-nc-nd/4.0/) · [CC BY](https://creativecommons.org/licenses/by/4.0/) · [YouTube 약관](https://www.youtube.com/static?template=terms)

| 집 ID / Home ID | 도면 / Plan | 영상 / Video | 창밖 사진 / Exterior image | 도면 출처 게시물 표시 / Plan page notice |
|---|---|---|---|---|
| jamsilraemianipark84a-full-auto-v1 | [도면](https://www.raemian.co.kr/upload/editor/image/images/000301/03_01_unit_plan_84a_1.jpg) | [영상](https://www.youtube.com/watch?v=-_vZOOkK7ug) | 기록 없음 | 확인 못 함 |
| dunsanxiipark84a-full-auto-v2 | [도면](https://xi.co.kr/Files/apt_area_kind/20230818_094603_444001.jpg) | [영상](https://www.youtube.com/watch?v=oM7SXYMmrdU) | 기록 없음 | 확인 못 함 |
| juanparkxiplatinum84b-full-auto-v2 | [도면](https://xi.co.kr/Files/apt_area_kind/20210604_103005_101001.jpg) | [영상](https://www.youtube.com/watch?v=6S2rYXkt6gM) | 기록 없음 | 확인 못 함 |
| beomeoxi84a-full-auto-v1 | [도면](https://xi.co.kr/Files/apt_area_kind/20220624_000125_183001.jpg) | [영상](https://www.youtube.com/watch?v=KJRk5XZd21E) | 기록 없음 | 확인 못 함 |
| raemianlagrande84a-full-auto-v2 | [도면](https://www.raemian.co.kr/upload/editor/image/images/000261/PC_84.9700A.jpg) | [영상](https://www.youtube.com/watch?v=yvPngG1QaC8) | 기록 없음 | 확인 못 함 |
| foreon84a-full-auto-v2 | [도면](https://hwanggum.tistory.com/529) | [영상1](https://www.youtube.com/watch?v=SrjaZkqmGyY) · [영상2](https://www.youtube.com/watch?v=0tx5gg9Vjco) | 기록 없음 | CC BY-NC-ND 4.0 |
| onebailey84a-full-auto-v2 | [도면](https://hwanggum.tistory.com/476) | [영상1](https://www.youtube.com/watch?v=j2iXHXIzFbQ) · [영상2](https://www.youtube.com/watch?v=sCIYGN3TH7g) | 기록 없음 | CC BY-NC-ND 4.0 |
| ujeonghanyang84-full-auto-v5 | [도면](https://ebyw.co.kr/ace-cube/) | [영상](https://www.youtube.com/watch?v=Pew9zdC-cnM) | 기록 없음 | 확인 못 함 |
| cheongjugreenity84a-full-auto-v4 | [도면](https://terynet.tistory.com/1106) | [영상](https://www.youtube.com/watch?v=kBoTQlS51xQ) | 기록 없음 | CC BY 4.0 |

README의 두 영상은 청주 집의 앱 화면을 녹화한 것이고, 대표 이미지는 각 영상에서 뽑았다. 도면과 영상 출처는 위 표의 `cheongjugreenity84a-full-auto-v4` 행에 있다.

The two README videos show the Cheongju home in the app. Each preview is a frame from its video. The Cheongju row above lists the floor plan and source footage.

## 이전 작업과 시험 자료 / Earlier builds and test fixtures

기존 빌드와 회귀 시험에 사용한 자료의 출처도 보존합니다.

| 집 ID / Home ID | 도면 / Plan | 영상 / Video | 창밖 사진 / Exterior image | 도면 출처 게시물 표시 / Plan page notice |
|---|---|---|---|---|
| woomioryong84a-auto-v1 | [도면](https://mor.lynn.co.kr/space-view-01) | [영상](https://www.youtube.com/watch?v=or5IGhPkiIA) | [창밖](https://www.youtube.com/watch?v=or5IGhPkiIA) | 확인 못 함 |
| iksanjeil84a-auto-v1 | [도면](https://bongyee.tistory.com/entry/iksan-jeil) | [영상](https://www.youtube.com/watch?v=Zj0f72WVKPk) | 기록 없음 | CC BY-NC-ND 4.0 |
| bongdamcentral84a-auto-v1 | [도면](https://moneyblue.tistory.com/631) | [영상](https://www.youtube.com/watch?v=I2kjiG6rWe0) | 기록 없음 | CC BY-NC-ND 4.0 |
| onebailey84a-mesh-v1 | [도면](https://hwanggum.tistory.com/476) | [영상1](https://www.youtube.com/watch?v=j2iXHXIzFbQ) · [영상2](https://www.youtube.com/watch?v=sCIYGN3TH7g) | [창밖](https://www.youtube.com/watch?v=j2iXHXIzFbQ) | CC BY-NC-ND 4.0 |
| raycounty84a-mesh-v1 | [도면](https://www.raemian.co.kr/sales/sub/s/reicounty?menuSeq=6412) | [영상1](https://www.youtube.com/watch?v=GqRxUGlr9Ao) · [영상2](https://www.youtube.com/watch?v=lZ7nA4E3rfg) | [창밖](https://www.youtube.com/watch?v=GqRxUGlr9Ao) | 확인 못 함 |
| foreon84a-mesh-v2 | [도면](https://hwanggum.tistory.com/529) | [영상1](https://www.youtube.com/watch?v=SrjaZkqmGyY) · [영상2](https://www.youtube.com/watch?v=0tx5gg9Vjco) | [창밖1](https://www.youtube.com/watch?v=SrjaZkqmGyY) · [창밖2](https://www.youtube.com/watch?v=SrjaZkqmGyY&t=94s) · [창밖3](https://www.youtube.com/watch?v=SrjaZkqmGyY&t=157s) | CC BY-NC-ND 4.0 |
| pyeongchon84b-mesh-v21 | [도면](https://smilesmiletax.tistory.com/706) | [영상](https://www.youtube.com/watch?v=ISewZ5b_69E) | [창밖](https://www.youtube.com/watch?v=ISewZ5b_69E) | CC BY 4.0 |
| pyeongchon84b-mesh-v18 | [도면](https://smilesmiletax.tistory.com/706) | [영상](https://www.youtube.com/watch?v=ISewZ5b_69E) | 기록 없음 | CC BY 4.0 |
| suwon84a-mesh-v7 | [도면](https://no1a.tistory.com/137) | [영상](https://www.youtube.com/watch?v=-jvetwGNUi8) | 기록 없음 | CC BY-NC-ND 4.0 |
| suwon84aot-mesh-v2 | [도면](https://azmicx.tistory.com/2269) | [영상](https://www.youtube.com/watch?v=CN65QHSaWDE) | 기록 없음 | CC BY-NC-ND 4.0 |
| woomioryong84a-mesh-v2 | [도면](https://mor.lynn.co.kr/space-view-01) | [영상](https://www.youtube.com/watch?v=or5IGhPkiIA) | 기록 없음 | 확인 못 함 |
| bangbae84a-mesh-v2 | [도면](http://dh-bangbae.co.kr/grand/type/type_info.asp) | [영상](https://www.youtube.com/watch?v=PwfLoA6u53s) | [창밖](https://www.youtube.com/watch?v=PwfLoA6u53s) | 확인 못 함 |

시험 자료에는 목록 밖 과거 우정 빌드의 창밖 참조 파일도 한 장 포함된다. [해당 영상](https://www.youtube.com/watch?v=Pew9zdC-cnM)
