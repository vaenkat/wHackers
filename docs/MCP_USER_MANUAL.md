# Procrastination Bouncer — Beginner's Guide & MCP User Manual

If you have never built or used **MCP (Model Context Protocol)** before, this guide explains what it is, how it works in Procrastination Bouncer, and how you will run and test it step by step.

---

## 1. What Is MCP (in Plain English)?

Think of **MCP (Model Context Protocol)** as a **USB-C port for AI assistants**.

Normally, an AI assistant (like Claude, Cursor, or Antigravity) can only chat with you. It cannot see your database or run your app's rules on its own.
An **MCP Server** is a small program you run that exposes **Tools** (safe, structured actions) to the AI assistant.

In **Procrastination Bouncer**:
- **The AI Assistant** talks to you in natural language (*"I missed DSA yesterday, move it to Tuesday evening"*).
- **The MCP Server** gives the AI safe tools like `get_commitments` and `propose_reschedule`.
- **The Commitment Integrity Gate** (inside our Python backend) checks the math and rules deterministically—so the AI **cannot** overwrite your schedule or double-book you.
- **The React Dashboard** is where *you* click **Approve** or **Reject** to make a reschedule official.

> **Golden Rule:** AI proposes → MCP validates → Student authorises → Database remembers.

---

## 2. The 3 Pieces You Will Run Locally

When the MVP is built, you will run three things on your machine (usually in separate terminals):

1. **PostgreSQL Database** (Supabase-hosted during development, or any standard PostgreSQL via `DATABASE_URL`): Stores your commitments, availability, proposals, and event history.
2. **Backend + MCP Server** (Python / FastAPI / MCP SDK v2):
   - Serves the **REST API** (`http://localhost:8000/api/...`) for the React dashboard.
   - Serves the **MCP Server** (via **Streamable HTTP** at `http://localhost:8000/mcp` or **stdio** for local desktop AI apps).
3. **Frontend Dashboard** (React + Vite at `http://localhost:5173`): Lets you view your schedule, set availability, and approve/reject AI proposals.

---

## 3. What Tools Does Our MCP Server Expose?

Any connected AI assistant will see these **15 tools**:

| Tool Name | What It Does | Modifies Your Schedule? |
| :--- | :--- | :--- |
| `create_commitment` | Adds a new study session/task | Creates a new `PLANNED` commitment |
| `get_commitments` | Lists commitments (filter by date, subject, status) | No (read-only) |
| `get_commitment` | Gets full details + version of one commitment | No (read-only) |
| `update_commitment` | Edits title, subject, description, priority, effort, or deadline | Updates metadata (schedule changes require Integrity Gate) |
| `start_commitment` | Starts a `PLANNED` session (`PLANNED` → `IN_PROGRESS`) | Updates status + logs `SESSION_STARTED` |
| `complete_commitment` | Completes a session with optional `actual_minutes` and `note` | Updates status + logs `COMMITMENT_COMPLETED` |
| `cancel_commitment` | Cancels a commitment with a reason | Updates status + logs `COMMITMENT_CANCELLED` |
| `get_daily_status` | Daily check-in: today's tasks, due today, overdue, and first-check reminder | Records first check of local day |
| `get_availability` | Shows your free study windows | No (read-only) |
| `set_availability` | Adds a study availability window | Adds availability |
| `check_schedule_feasibility` | Dry-run check: would a new time work? | No (read-only) |
| `propose_reschedule` | Creates a reschedule **proposal** + runs feasibility check | **No** (only creates a `PENDING` proposal) |
| `get_proposal` | Reads a proposal's status, conflicts, and warnings | No (read-only) |
| `record_outcome` | Marks a session `IN_PROGRESS`, `COMPLETED`, or `MISSED` | Updates status + logs event |
| `get_commitment_history` | Shows the full timeline of events for a commitment | No (read-only) |

Notice there is **no** silent `overwrite_commitment` tool. Even `propose_reschedule` only creates a proposal for you to review on the dashboard.

---

## 4. How to Test Your MCP Server (Before Connecting an AI)

The easiest way to test an MCP server without guessing what an AI is doing is **MCP Inspector**—an official visual web tool from Anthropic/MCP.

Once Phase 3 is implemented, you will test it like this:

### Option A: Test via Streamable HTTP (Recommended)
1. Start the backend server (we will provide the exact `uv run ...` command in `README.md` once Phase 1–3 are built).
2. In a new terminal, launch MCP Inspector:
   ```bash
   npx @modelcontextprotocol/inspector
   ```
3. Your browser will open the MCP Inspector UI:
   - Set **Transport Type** to `Streamable HTTP`.
   - Set **URL** to `http://localhost:8000/mcp`.
   - Click **Connect**.
4. Click **List Tools** — you should see all 10 Procrastination Bouncer tools.
5. Click `get_commitments` → **Run Tool** to see your seeded commitments as structured JSON.

### Option B: Test via `stdio` (Local Subprocess)
If you want MCP Inspector to start the Python MCP server directly:
```bash
npx @modelcontextprotocol/inspector uv run python -m app.mcp.server
```
*(Exact module path will be finalized in Phase 3 and updated in `README.md`.)*

---

## 5. How to Connect an AI Client to Procrastination Bouncer

After verifying in MCP Inspector, you can connect an AI host (such as **Claude Desktop**, **Cursor**, or **Antigravity**):

### Example Configuration (Streamable HTTP)
Most modern MCP hosts accept a JSON config block like:
```json
{
  "mcpServers": {
    "procrastination-bouncer": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

### Example Configuration (`stdio` for Desktop Clients)
For clients that launch the server locally via command line (like Claude Desktop's `claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "procrastination-bouncer": {
      "command": "uv",
      "args": [
        "--directory",
        "D:/Programing class/github/wHackers/wHackers",
        "run",
        "python",
        "-m",
        "app.mcp.server"
      ]
    }
  }
}
```

---

## 6. Walking Through the MVP Demo (What to Try)

Once Phases 1–4 are complete, try this exact flow:

1. **Initial Setup (Dashboard or Seed Script):**
   - DSA: Monday 6 PM – 8 PM (Deadline: Thursday)
   - DBMS: Tuesday 6 PM – 8 PM
   - Mathematics: Wednesday 5 PM – 7 PM
   - Availability configured for Monday–Thursday evenings.
2. **Miss a Session:** Mark Monday's DSA session as `MISSED` in the dashboard.
3. **Ask the AI:**
   > *"I missed my DSA session yesterday. Move it to Tuesday evening from 6 PM to 8 PM."*
4. **Watch the Integrity Gate Work:**
   - The AI calls `get_commitments` and `propose_reschedule`.
   - The MCP server detects the **hard conflict** with DBMS (Tuesday 6 PM – 8 PM) and returns `INFEASIBLE` with conflict details.
   - The AI explains why Tuesday 6–8 PM doesn't work and checks your availability (`get_availability`) to suggest a free slot (e.g., Tuesday 8 PM – 10 PM or Thursday afternoon).
5. **Propose & Approve:**
   - The AI calls `propose_reschedule` for the valid alternative slot.
   - You open the **React Dashboard**, review the proposal, and click **Approve**.
6. **Verify History:**
   - Open the **History Timeline** for DSA: the original Monday session, the `MISSED` event, the rejected/infeasible Tuesday proposal, and the approved reschedule are all preserved.

---

## 7. Common Beginner Pitfalls & Troubleshooting

| Problem | Why It Happens | How to Fix |
| :--- | :--- | :--- |
| **`Connection refused` on `localhost:8000`** | The FastAPI/MCP server isn't running yet. | Start the backend terminal first and wait for `Uvicorn running on http://0.0.0.0:8000`. |
| **Database connection error** | Missing/invalid `DATABASE_URL` in `.env`, SSL mode issue, or Supabase project paused. | Verify `DATABASE_URL` in `.env` (using `postgresql+psycopg://...?sslmode=require`), confirm the Supabase database is active, and run `uv run alembic upgrade head`. |
| **MCP Inspector shows 0 tools** | Wrong transport (`SSE` vs `Streamable HTTP`) or wrong URL path. | Make sure Transport is `Streamable HTTP` and URL ends with `/mcp`. |
| **AI says "I rescheduled it" without asking** | You didn't connect the MCP server, or the AI is hallucinating without calling tools. | Check that the tool call actually appeared in the AI's tool log, and check the Dashboard's **Pending Proposals** tab. |
| **Approve button is disabled on Dashboard** | A **hard constraint** (overlap or outside availability) was violated. | Ask the AI for an alternative time that fits your declared availability. |
| **`INSUFFICIENT_DATA` returned** | Commitment has no `estimated_minutes`, or you haven't set any availability windows before the deadline. | Add availability intervals in the Dashboard (or via `set_availability`). |
