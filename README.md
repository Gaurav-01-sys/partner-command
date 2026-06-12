# Partner Management Command Center
### Linear RAG + NVIDIA LLM + Markdown Table Context

A unified partner analytics app across:
**Microsoft** · **Snowflake** · **dbt** · **Databricks** · **Coalesce** · **AI Query**

## Quick Start

```powershell
pip install -r requirements.txt

# Load `.env` into the current PowerShell session
Get-Content .env | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)\s*=\s*(.*)\s*$') {
        [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
    }
}

python app.py
```

Open the Gradio app at `http://localhost:7860`.

## LLM Backend

The app now uses NVIDIA's OpenAI-compatible endpoint instead of Groq or OpenRouter.
Set these environment variables:

```env
NVIDIA_API_KEY=your-nvidia-api-key
NVIDIA_API_BASE=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=minimaxai/minimax-m2.7
NVIDIA_FALLBACK_MODEL=nvidia/llama-3.3-nemotron-super-49b-v1.5
```

## What Changed

- The old DB-GPT compose wiring is removed.
- The AI query path now uses the linear RAG retriever only.
- Table previews are converted to markdown with `markitdown` when available.
- Dash and Gradio both show visible loading state while the model is responding.

## Run the Dash App

```powershell
python dash_app.py
```

Dash prints a local URL and, if `pyngrok` is installed, a shareable public link.

## Mini Anvil Alternative

`mini_anvil_demo.py` provides a small Anvil-style UI built on top of the local Gradio runtime.

```powershell
python mini_anvil_demo.py
```

To create a shareable link:

```powershell
$env:MINI_ANVIL_SHARE="1"
python mini_anvil_demo.py
```

## Architecture

```text
app.py                Gradio dashboard
dash_app.py           Dash dashboard
mini_anvil_demo.py    Small Anvil-style launcher
utils/linear_query_engine.py   NVIDIA-backed answer engine
utils/linear_rag_engine.py     Markdown retrieval over CSV tables
utils/tablerag_engine.py       Compatibility wrapper for older imports
data/                          Synthetic partner datasets
```

## Notes

- `docker-compose.yml` is intentionally empty now.
- The AI query tab is designed for conversational retrieval over the local CSV data.
- If you want to connect live warehouses later, extend `utils/linear_query_engine.py`.
