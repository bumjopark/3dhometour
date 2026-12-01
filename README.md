# Roomtour

[한국어](README.ko.md)

Roomtour turns an apartment floor plan and a video tour into a 3D home you can walk through in your browser. Choose a room, look around, or replay how the home was built.

Live demo (browse only): https://hometour.coco-ai.shop/

| Watch the home take shape · 1 min 28 sec | Walk through the home · 52 sec |
| --- | --- |
| [![Floor plan with room labels during the build replay](demo-media/build.webp)](demo-media/build.mp4) | [![Living room facing the window](demo-media/walk.webp)](demo-media/walk.mp4) |

Click a preview to open the full video (mp4); use View raw to download it.

## Scope and limitations

Roomtour is designed for Korean apartment plans around 84 m². Dimensions are estimates and furniture illustrates a possible layout. A window may show footage from elsewhere in the same apartment complex or a representative landscape.

## Requirements

Use Linux, or WSL2 on Windows. Install Python with venv support and put Node.js and npm on your PATH. The host was tested with Python 3.12.3. Node.js must match [.nvmrc](.nvmrc) exactly, currently 24.22.1. Use a WebGL-capable browser for tours.

Building your own home also requires an OpenAI API key and a GPU workspace, either local or accessible over SSH. The GPU environment was tested with Python 3.10. Local GPU builds were tested on NVIDIA hardware.

## Quick start

From the project root, install the dependencies, build the viewer and start the local app. Browsing the included homes requires no API key or GPU workspace.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
scripts/with-node.sh npm --prefix viewer ci
scripts/with-node.sh npm --prefix viewer run build
scripts/with-node.sh .venv/bin/python scripts/roomtour.py app
```

Open the address printed in the terminal. The library features 9 homes built automatically from a floor plan and a video tour. No one edited their layouts by hand. Choose **English** or **한국어**, then **Open tour** on a home card. Keep the terminal open while browsing. Press Ctrl+C there when finished.

## Build a home

From the project root, create your private configuration from the template.

```sh
cp -n .env.example .env
```

Edit `.env` before continuing. The settings are listed in [.env.example](.env.example).

| Setting | What to enter |
|---|---|
| `ROOMTOUR_GPU_MODE` | Choose `local` or `ssh`. |
| `ROOMTOUR_GPU_ROOT`, `ROOMTOUR_GPU_PYTHON`, `ROOMTOUR_GPU_DEVICES` | Set absolute paths for the workspace and its virtual-environment Python on the GPU machine. For a new environment, the interpreter path must end in `bin/python`. Select the GPU device indices to use. |
| `ROOMTOUR_GPU_SSH_HOST`, `ROOMTOUR_GPU_SSH_CONFIG` | For SSH, supply a host alias with non-interactive access. The SSH configuration file is optional. |
| `OPENAI_API_KEY`, `ROOMTOUR_OPENAI_BASE_URL`, `ROOMTOUR_MONTHLY_BUDGET_USD` | Set your key. The endpoint override is optional. The default monthly model budget is USD 20. |
| `ROOMTOUR_CPUS`, `ROOMTOUR_NICE` | Optional CPU affinity and scheduling priority for builds. |
| `ROOMTOUR_WORK_DIR`, `ROOMTOUR_USAGE_LEDGER`, `ROOMTOUR_WINDOW_VIDEO_DIR` | Optional private locations inside the project for builds, the usage ledger and window footage. |

Prepare the GPU environment and model weights, then check the configuration. Continue when the check passes.

```sh
.venv/bin/python scripts/roomtour.py gpu-setup --base-python python3.10
scripts/with-node.sh .venv/bin/python scripts/roomtour.py check
```

Set the shell variables `PLAN` to your floor-plan image path, `VIDEO` to a local video path or YouTube address, and `TITLE` to the name for your home. Run the build and read its result directory from the final output.

```sh
scripts/with-node.sh .venv/bin/python scripts/roomtour.py build --plan "$PLAN" --video "$VIDEO" --title "$TITLE"
```

To inspect progress from another terminal, set `BUILD_ID` to the running home's ID and use this command.

```sh
.venv/bin/python scripts/roomtour.py live --id "$BUILD_ID"
```

For a browser build, start the app as in Quick start. Choose **Build a home**, enter the name and upload the plan. Choose **My video files** to upload footage, or enter a YouTube address. Select **Start build** to follow progress. The finished tour appears under **My homes**.

## Time and cost

Times and GPT costs below are measurements for the indicated inputs.

| Run | Observed result |
|---|---|
| First attempt on each of 5 previously unseen homes | All 5 homes were built and 2 met every target. Each took 23–88 minutes and cost USD 0.29–1.31. |
| Command-line builds of the Jamsil apartment, run twice | 23.6–25.7 minutes, USD 0.41–0.43, and 12/12 rooms. |
| Browser build of Jamsil with a local video, run once | 35.2 minutes and USD 0.448. |
| Fresh GPU environment, installed once | Setup took 42 minutes. The workspace occupied 8.36 GB by the end of the run. |

## Tests

After Quick start, stop the app and run these commands from the project root. They run the Python and viewer tests and validate the included homes and their assets.

```sh
.venv/bin/python -m pip install -r requirements-test.txt
scripts/with-node.sh .venv/bin/python -m playwright install chromium
scripts/with-node.sh .venv/bin/python -m unittest discover -s tests
scripts/with-node.sh npm --prefix viewer test
scripts/with-node.sh npm --prefix viewer run validate
```

## Terms of use

The code uses the MIT license. The included home materials have separate terms, listed by source. The repository omits the source video files. Check that you have permission to use any plans and footage you supply. [Code license](LICENSE) · [Third-party materials](THIRD-PARTY.md)
