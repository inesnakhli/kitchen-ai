# Installing kitchen-ai on Windows, step by step

This guide assumes no technical background. Everything happens in normal Windows: you install a few
programs, then copy and paste commands into **PowerShell**, the command window built into Windows. Each
command is explained.

Plan for **about 2 hours** the first time, mostly spent waiting for downloads. You can stop at any step and
come back later: nothing is lost.

---

## What you are going to install, and why

| Program | What it is, in one sentence | Needed for |
|---|---|---|
| **Docker Desktop** | Runs ready-made "boxes" (containers) holding the database and the AI models, so you don't have to install each one by hand. | all 3 projects |
| **Python** | The programming language the projects are written in. | project 1 |
| **k3d and kubectl** | A mini Kubernetes cluster, the system companies use to run applications on servers. | project 3 only |

---

## Step 0: Check your computer (5 minutes)

1. **Windows version.** Press the Windows key, type `winver` and press Enter. You need **Windows 10
   (version 22H2)** or **Windows 11**. If you have an older version, run Windows Update first.
2. **Memory (RAM).** Open *Settings* > *System* > *About*. Next to *Installed RAM* you need **8 GB**. With
   4 GB, projects 1 and 2 will work slowly and project 3 won't fit.
3. **Free disk space.** Open *File Explorer* > *This PC*. You need about **25 GB free** on drive C:.
4. **Virtualization.** Press `Ctrl + Shift + Esc` to open the Task Manager, go to the *Performance* tab,
   click *CPU*. At the bottom right, *Virtualization* must say **Enabled**. Docker needs it.
   - If it says *Disabled*, it has to be turned on in the BIOS. The steps depend on the laptop brand:
     search the web for "enable virtualization" plus your laptop model. It is a one-time setting.
5. **Administrator rights.** You need to be able to install software on this computer.

---

## How to use PowerShell (read once)

- **Open it:** click Start, type `PowerShell`, press Enter. A blue (or black) window opens.
- **Paste a command:** copy it from this guide, then **right-click** inside the PowerShell window. Press
  **Enter** to run it.
- **Paste blocks one line at a time** when a block has several lines. That way, if one line shows an error,
  you see exactly which one.
- When a command runs, wait until you see the prompt again (a line ending with `>`) before the next one.
- Red text means an error. The *If something goes wrong* table at the end covers the common ones.

---

## Step 1: Allow scripts to run (2 minutes, one time)

By default, Windows blocks every PowerShell script, including the small ones these projects use. Open
PowerShell and paste:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Type `Y` and press Enter if asked.

This only affects your Windows account. It lets you run scripts that are on your computer, while scripts
downloaded from the internet stay blocked until you unblock them yourself. That's what you'll do for this
project in step 5, because you trust it.

---

## Step 2: Install Docker Desktop (15 minutes + maybe 1 restart)

1. In PowerShell, paste:

   ```powershell
   winget install -e --id Docker.DockerDesktop
   ```

   Accept the questions (type `Y` if asked). If `winget` isn't recognized, download the installer from
   https://www.docker.com/products/docker-desktop/ instead.
2. If the installer offers it, keep **"Use WSL 2"** checked. WSL 2 is the engine Docker uses in the
   background; you won't have to touch it. **Restart** the computer if asked.
3. Open **Docker Desktop** from the Start menu. Accept the terms; you can skip creating an account. If it
   says WSL needs an update, click the button it shows (or run `wsl --update` in PowerShell).
4. Wait until the bottom-left corner of Docker Desktop says **Engine running**.
5. Check that it works. In PowerShell:

   ```powershell
   docker run hello-world
   ```

   You should see a message starting with **"Hello from Docker!"**.

> **Important:** Docker Desktop must be **open** (whale icon near the clock) every time you use the
> projects. If a command says `Cannot connect to the Docker daemon` or similar, Docker Desktop isn't running.

---

## Step 3: Leave enough memory for Windows (5 minutes)

Without a limit, Docker can take almost all the memory and make Windows freeze.

1. Right-click the **whale icon** near the clock and choose **Quit Docker Desktop**.
2. In PowerShell, paste:

   ```powershell
   notepad "$env:USERPROFILE\.wslconfig"
   ```

   Notepad asks whether to create the file: click **Yes**.
3. Paste these three lines, then save (`Ctrl + S`) and close Notepad:

   ```ini
   [wsl2]
   memory=6GB
   swap=4GB
   ```

4. Back in PowerShell, apply the change:

   ```powershell
   wsl --shutdown
   ```

5. Open Docker Desktop again and wait for **Engine running**.

---

## Step 4: Install Python (10 minutes)

1. Go to https://www.python.org/downloads/windows/ and download the latest **Python 3.12** "Windows
   installer (64-bit)". (3.11 and 3.13 work too.)
2. Run it. On the first screen, **check "Add python.exe to PATH"** at the bottom, then click **Install Now**.
3. **Close PowerShell and open a new one** (so it notices the new program), then check:

   ```powershell
   py --version
   ```

   It should print `Python 3.12.x`.

---

## Step 5: Put the project files in place (5 minutes)

1. Download `kitchen-ai.zip` to your **Downloads** folder (if it's not already there).
2. In PowerShell, unzip it into your user folder:

   ```powershell
   Expand-Archive -Path "$HOME\Downloads\kitchen-ai.zip" -DestinationPath $HOME
   ```

   This creates the folder `C:\Users\<your name>\kitchen-ai`.
3. Tell Windows you trust these files (otherwise it blocks the project's scripts, see step 1):

   ```powershell
   Get-ChildItem -Recurse "$HOME\kitchen-ai" | Unblock-File
   ```

4. To see the files in File Explorer at any time:

   ```powershell
   explorer "$HOME\kitchen-ai"
   ```

---

## Step 6: Project 2, the recipe chatbot (30 to 45 minutes, mostly downloads)

We start with this one because project 1 uses it. It runs entirely in Docker: no Python needed.

1. Go to the project folder and start everything (the database, the AI models, the website):

   ```powershell
   cd "$HOME\kitchen-ai\recipe-chat"
   docker compose up -d --build
   ```

   The first time, this downloads about **2.5 GB**. Depending on your connection it takes 10 to 30 minutes.

2. Check that everything is running:

   ```powershell
   docker compose ps
   ```

   The lines `db`, `ollama`, `api` and `mcp` should say **Up** (or *running*). If `api` isn't there yet,
   wait a minute and try again. (`ollama-pull` doesn't appear in the list: it downloads the models, then
   stops.)

3. Load the sample recipes into the database (a few seconds):

   ```powershell
   docker compose exec api python -m recipe_chat.ingest --markdown data/sample
   ```

4. **Try it in your browser.** Open http://localhost:8000/docs in Chrome or Edge. Click **POST /ask** >
   **Try it out**, replace the example text with:

   ```json
   {"question": "What can I cook with courgettes and feta?"}
   ```

   then click **Execute**. Wait 15 to 60 seconds: the answer appears below, with the recipe it comes from.

5. *(Optional)* Measure its quality with the 12 test questions (5 to 8 minutes):

   ```powershell
   docker compose exec api python eval/run_eval.py
   ```

---

## Step 7: Project 1, the meal planner (20 minutes)

This one uses the AI engine started in step 6, so leave project 2 running.

1. Download the planning model (about 2 GB, into the same AI container):

   ```powershell
   cd "$HOME\kitchen-ai\recipe-chat"
   docker compose exec ollama ollama pull qwen2.5:3b
   ```

2. Install the meal planner. The first line goes to its folder, the second creates a private space for its
   Python libraries, the third turns that space on, the last installs everything (2 to 5 minutes):

   ```powershell
   cd "$HOME\kitchen-ai\meal-planner"
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e .
   ```

   You'll see `(.venv)` at the start of the line: that means the private space is on.
   (If you installed another Python version, replace `3.12` with it, e.g. `py -3.13`.)

3. Create the settings file and connect the planner to the recipe chatbot:

   ```powershell
   copy .env.example .env
   notepad .env
   ```

   In Notepad, find the line `# RECIPE_MCP_URL=http://localhost:8001/mcp` and **delete the `# ` at the
   start** so it reads `RECIPE_MCP_URL=http://localhost:8001/mcp`. Save and close.

4. Fill the fridge with the example and look at it:

   ```powershell
   meal-planner pantry load examples\pantry.json
   meal-planner pantry list
   ```

5. Plan the week:

   ```powershell
   meal-planner plan
   ```

   After 1 to 3 minutes, the plan appears. Press **Enter** to accept it, or type what you want changed (for
   example `no chicken two days in a row`) and press Enter. Then look at the shopping list:

   ```powershell
   meal-planner shopping list
   ```

6. **Measure it (Proof of Value)**: runs the 10 test fridges, takes 15 to 30 minutes:

   ```powershell
   python eval\run_eval.py
   ```

   The summary is saved in `eval\results\`. To compare with planning by hand, open
   `eval\manual_baseline.csv` in Excel, fill in your own minutes per scenario, and save it (keep the CSV
   format when Excel asks).

> **Every time you open a new PowerShell window** to use the meal planner, first run these two lines:
>
> ```powershell
> cd "$HOME\kitchen-ai\meal-planner"
> .\.venv\Scripts\Activate.ps1
> ```
>
> To use the planner without the recipe chatbot, start only the AI engine with
> `docker compose up -d ollama` in the `recipe-chat` folder, and put the `#` back in front of the
> `RECIPE_MCP_URL` line in `.env`.

---

## Step 8: Project 3, the benchmark on Kubernetes (1 to 1.5 hours)

This project needs all the memory, so first **stop project 2**:

```powershell
cd "$HOME\kitchen-ai\recipe-chat"
docker compose down
```

This only stops it: the recipes and downloaded models are kept for next time. (Do **not** add `-v` to
that command: `docker compose down -v` deletes them.)

1. Install the two Kubernetes tools:

   ```powershell
   winget install -e --id k3d.k3d
   winget install -e --id Kubernetes.kubectl
   ```

   **Close PowerShell and open a new one**, then check that both print a version number:

   ```powershell
   k3d version
   kubectl version --client
   ```

2. Create the mini-cluster and install everything in it. The first time, this takes 10 to 20 minutes:

   ```powershell
   cd "$HOME\kitchen-ai\llmops-bench"
   .\scripts\cluster-up.ps1
   ```

   It ends with the green message **"Cluster ready."**

3. Open the monitoring dashboard. This command keeps running: leave the window open.

   ```powershell
   kubectl -n llm-bench port-forward svc/grafana 3000:3000
   ```

   Then open http://localhost:3000 in your browser. The **LLM bench** dashboard is empty for now.

4. **Open a second PowerShell window** and start the benchmark (30 to 45 minutes):

   ```powershell
   cd "$HOME\kitchen-ai\llmops-bench"
   .\scripts\run-bench.ps1
   ```

   You can watch the dashboard fill in while it runs. At the end, the report is saved in the `results`
   folder. Open it with:

   ```powershell
   explorer results
   ```

5. When you're done, delete the cluster to free up space. The script asks for confirmation first, because
   this also deletes the models downloaded for the benchmark (about 8 GB). They will be downloaded again
   next time.

   ```powershell
   .\scripts\cluster-down.ps1
   ```

---

## Everyday use

- **Start**: open Docker Desktop, wait for *Engine running*, then in PowerShell:
  `cd "$HOME\kitchen-ai\recipe-chat"` followed by `docker compose up -d`.
- **Stop**: `docker compose down` in the same folder, then quit Docker Desktop (whale icon > *Quit*) to
  free memory.
- Closing PowerShell doesn't stop anything that runs in Docker.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `...cannot be loaded because running scripts is disabled on this system` | Step 1 wasn't done: run the `Set-ExecutionPolicy` command, then try again. |
| `...is not digitally signed` or `cannot be loaded... not trusted` | The files are still blocked: redo step 5, point 3 (`Unblock-File`). |
| `docker` / `k3d` / `kubectl` / `py` `is not recognized as the name of a cmdlet` | The program isn't installed, or PowerShell was opened before installing it: close PowerShell, open a new one, try again. |
| `Cannot connect to the Docker daemon` or `error during connect` | Open Docker Desktop and wait for *Engine running*. |
| Docker Desktop says *Virtualization support not detected* | See step 0, point 4. |
| `Expand-Archive: ... already exists` | The folder is already there from a previous try. Delete `C:\Users\<your name>\kitchen-ai` in File Explorer, or skip this step. |
| `meal-planner is not recognized` | The private space isn't on: run `.\.venv\Scripts\Activate.ps1` in the `meal-planner` folder. |
| `Connection refused` / `ConnectError` with port 11434 or 8001 | Project 2 isn't running: `docker compose up -d` in the `recipe-chat` folder. |
| `model "qwen2.5:3b" not found` | Redo step 7, point 1. |
| `bind: address already in use` / `port is already allocated` for 11434 | The Ollama app for Windows is also installed and running. Quit it (icon near the clock) or uninstall it: these projects use the one in Docker. |
| The computer becomes very slow | Close Chrome and other heavy programs. Run only one project at a time. |
| http://localhost:8000 doesn't open | Run `docker compose ps` in `recipe-chat`. If `api` isn't Up, see why with `docker compose logs api`. |

If an error isn't in this table, copy the last 20 lines from the PowerShell window and search for them, or
ask someone who knows the project. The error message almost always says what's wrong.
