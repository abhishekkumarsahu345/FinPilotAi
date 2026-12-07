# FinPilot AI Assistant - SIMPLE FLOW EXPLANATION

## The Big Picture (In Plain English)

Imagine you have a question about your business invoices. You ask the AI assistant, and here's what happens:

1. **You ask a question** (via the browser)
2. **The question goes to the backend** (Python server)
3. **The backend talks to the LLM** (ChatGPT/Grok/Gemini)
4. **The LLM decides what tool to use** (e.g., "I need to look up overdue invoices")
5. **The backend runs that tool** (queries the database)
6. **The database sends data back** (list of overdue invoices)
7. **The LLM reads that data** and writes an answer
8. **The answer comes back to you** in the browser

**Key idea:** The LLM doesn't directly talk to the database. It only talks to us, we run tools, and we give it results.

---

## Step-by-Step Flow

### STEP 1: You Click "Ask"

**Where:** Browser (React app)  
**File:** `frontend/src/App.tsx`  
**What happens:**

```
You type: "How much is overdue?"
You click: [Ask] button

This calls the askAI() function:
- Takes your question text
- Sends it to the backend via HTTP
```

---

### STEP 2: Question Arrives at Backend

**Where:** Django server (Python)  
**URL:** `POST /api/v1/assistant/`  
**File:** `backend/ai_assistant/views.py` (function: `ask_assistant`)

**What the backend does:**

1. **Checks if you're logged in** ✓ You are, so continue
2. **Checks if you belong to an organization** ✓ You do, so continue
3. **Validates your question**
   - Is it empty? No, you have "How much is overdue?"
   - Is it too long? No, it's only 23 characters
4. **Decides which AI service to use**
   - Is OpenAI key available? Yes
   - Use OpenAI (GPT-4o-mini model)

---

### STEP 3: Backend Sends Question to LLM

**Where:** Backend Python code  
**File:** `backend/ai_assistant/views.py` (function: `_execute_with_function_calling`)

**What the backend does:**

Creates a list of messages to send to the LLM:

```
Message 1 (System): "You are a financial assistant. RULES: Never invent data..."
Message 2 (User): "How much is overdue?"
```

Also sends a list of **14 tools** the LLM can use (tool definitions).

**Calls the LLM** with this:
- These messages
- The list of tools
- Other settings (temperature=0.1 means "be careful, not creative")

---

### STEP 4: LLM Decides What To Do

**Where:** ChatGPT/Grok/Gemini (external service)

The LLM reads your question: "How much is overdue?"

The LLM looks at the 14 available tools and thinks:
- "This question is asking for a summary number"
- "I should use the tool called `get_receivables_summary`"
- "This tool doesn't need any arguments"

The LLM tells us: **"I want to call this tool"**

---

### STEP 5: Backend Runs the Tool

**Where:** Backend Python code  
**File:** `backend/ai_assistant/tools.py` (function: `get_receivables_summary`)

**What the backend does:**

```python
# Runs this Python function:
def get_receivables_summary(org):
    # Looks at all issued invoices for your organization
    # For each invoice, calculates: total - paid = balance
    # Counts which ones are overdue (due date has passed)
    # Returns the total overdue amount
    
    # Returns something like:
    return {
        "outstanding_minor": 12000000,  # ₹120,000 total
        "overdue_minor": 8000000,       # ₹80,000 overdue
        "due_next_7_days_minor": 4000000  # ₹40,000 due soon
    }
```

This queries the **PostgreSQL database** to get invoice data.

---

### STEP 6: Backend Sends Tool Result Back to LLM

**Where:** Backend Python code  
**File:** `backend/ai_assistant/views.py`

The backend takes the tool result (the numbers above) and sends it **back to the LLM** as a new message:

```
Message 1 (System): "You are a financial assistant..."
Message 2 (User): "How much is overdue?"
Message 3 (Tool): {
    "outstanding_minor": 12000000,
    "overdue_minor": 8000000,
    "due_next_7_days_minor": 4000000
}
```

---

### STEP 7: LLM Decides: Call More Tools or Answer?

**Where:** ChatGPT/Grok/Gemini

The LLM looks at the tool result and thinks:
- "I have the overdue amount now: ₹80,000"
- "The user asked 'How much is overdue?' - I have the answer"
- "I don't need to call more tools"
- "I'll write my answer now"

The LLM writes:
```
"You have ₹80,000 overdue across 2 invoices. 
Invoice INV-001 (₹50,000) due on January 10. 
Invoice INV-002 (₹30,000) due on January 5."
```

The LLM tells us: **"I'm done. Here's my answer. No more tools."**

---

### STEP 8: Backend Sends Answer to Browser

**Where:** Backend Python code  
**File:** `backend/ai_assistant/views.py`

The backend:
1. Takes the answer text from the LLM
2. Records what tools were used (for audit)
3. Records how many tokens the LLM used (for billing)
4. Sends back to the browser:

```json
{
  "answer": "You have ₹80,000 overdue across 2 invoices...",
  "basis": {
    "tools_used": ["get_receivables_summary"],
    "request_id": "abc-123-def"
  }
}
```

---

### STEP 9: Browser Shows Answer

**Where:** React app (browser)  
**File:** `frontend/src/App.tsx`

The browser:
1. Receives the answer JSON
2. Removes the "loading" spinner
3. Shows the answer text

**You see:**
```
✓ Answer
You have ₹80,000 overdue across 2 invoices. 
Invoice INV-001 (₹50,000) due on January 10. 
Invoice INV-002 (₹30,000) due on January 5.
```

---

## The Loop (For Complex Questions)

If your question is complex, the loop might go:

```
Iteration 1:
  - LLM: "I need to call get_top_overdue_customers"
  - Backend: Runs tool, returns [customer1, customer2, ...]
  - Backend sends result back to LLM

Iteration 2:
  - LLM: "Now I need to call get_customer_details for customer1"
  - Backend: Runs tool, returns {name, email, phone, ...}
  - Backend sends result back to LLM

Iteration 3:
  - LLM: "I have enough info now. I'll write my answer."
  - Backend: Gets the answer text
  - Sends to browser

Browser shows the answer.
```

**Max iterations:** 6. If the LLM hasn't answered by then, we give up.

---

## The Database Query Example

When we call `get_receivables_summary()`, it does something like:

```python
# Pseudo-code (simplified)
invoices = SELECT * FROM invoices WHERE organization_id = your_org AND status = 'issued'

total_overdue = 0
for each invoice:
    amount_paid = SELECT SUM(amount) FROM payments WHERE invoice_id = invoice.id
    balance = invoice.total - amount_paid
    
    if invoice.due_date < today:
        total_overdue = total_overdue + balance

return {"overdue_minor": total_overdue}
```

---

## Organization Isolation (Security)

**Key rule:** Every query is scoped to YOUR organization.

```python
# Every tool does this:
invoices = Invoice.objects.filter(organization=org)  # <-- YOUR ORG ONLY

# So:
# - Your organization sees YOUR data only
# - Other organizations can't see your invoices
# - The LLM can't bypass this
```

---

## Read-Only (Safety)

**All tools are read-only.** They only SELECT data:

- ✓ `get_receivables_summary()` → reads invoices
- ✓ `query_data()` → reads customers
- ✓ `get_top_overdue_customers()` → reads invoices and customers
- ✗ NO tool can INSERT, UPDATE, or DELETE

The LLM can't create, modify, or delete anything.

---

## The 14 Tools (Simple Descriptions)

1. **query_data** → Ask any question about customers/invoices/payments
2. **get_schema_help** → Show available fields for query_data
3. **get_receivables_summary** → How much money is owed?
4. **get_top_overdue_customers** → Which customers owe the most?
5. **get_invoices_due_range** → What's due this week/month?
6. **get_late_paying_customers** → Who pays late?
7. **get_forecast_summary** → Cash flow prediction
8. **get_customer_details** → Full info about one customer
9. **get_customer_invoices** → All invoices for a customer
10. **get_customer_payments** → Payment history for a customer
11. **get_invoice_details** → Full details of one invoice
12. **get_payment_details** → Full details of one payment
13. **search_customers** → Find customers by name
14. **get_recent_activity** → Latest transactions

---

## Error Handling (Simple Version)

**If something goes wrong:**

```
1. API key expired?
   → Show: "AI service unavailable. Check your API key."
   → HTTP 503

2. Rate limit hit (quota exceeded)?
   → Show: "API quota exhausted. Update your key."
   → HTTP 503

3. User question is empty?
   → Show: "Question is required."
   → HTTP 400

4. Database error?
   → Show: "Unable to retrieve financial data."
   → HTTP 500

5. Question too long (>2000 chars)?
   → Show: "Question must not exceed 2000 characters."
   → HTTP 400
```

Each error is logged with a request ID so support can help.

---

## Data Storage (What Gets Logged)

**What we keep (audit log):**
- ✓ Which organization asked
- ✓ Which user asked
- ✓ Which tools were used
- ✓ Success or failure
- ✓ How many tokens the LLM used

**What we DON'T keep (privacy):**
- ✗ The actual question text
- ✗ The actual answer text
- ✗ Arguments passed to tools

---

## Summary Diagram

```
┌─────────────────┐
│  You (Browser)  │
└────────┬────────┘
         │ 1. Type question
         │ 2. Click Ask
         │ 3. POST /api/v1/assistant/
         ▼
┌─────────────────────────────────┐
│  Backend (Django)               │
│  - Validate input               │
│  - Pick LLM provider            │
│  - Build message list           │
└────────┬────────────────────────┘
         │ 4. Send to LLM
         │ 5. Here are 14 tools
         ▼
┌─────────────────────────────────┐
│  LLM (ChatGPT/Grok/Gemini)     │
│  - Read question                │
│  - Pick a tool                  │
│  - Say: "Call this tool"        │
└────────┬────────────────────────┘
         │ 6. Tool name + arguments
         ▼
┌─────────────────────────────────┐
│  Backend (Tool Execution)       │
│  - Run the tool function        │
│  - Query database               │
│  - Get results                  │
└────────┬────────────────────────┘
         │ 7. Here's the data
         ▼
┌─────────────────────────────────┐
│  LLM (Again)                    │
│  - Read the data                │
│  - Write answer text            │
│  - Say: "I'm done, here's my    │
│    answer"                      │
└────────┬────────────────────────┘
         │ 8. Answer text
         ▼
┌─────────────────┐
│  You (Browser)  │  9. See the answer
└─────────────────┘
```

---

## Common Questions

**Q: Can the LLM see the database directly?**  
A: No. The LLM only talks to us. We decide which tools to run and what data to show it.

**Q: Can the LLM delete invoices?**  
A: No. All tools are read-only. The LLM can't insert, update, or delete anything.

**Q: What if two companies use this?**  
A: Each sees only their own data. The database filters by organization on every query.

**Q: What if the question is bad?**  
A: The backend checks the question first. Too long? Too short? Invalid? We reject it before calling the LLM.

**Q: Why is there a loop (max 6 iterations)?**  
A: Some questions need multiple tool calls. "Show me overdue invoices and which customer owes the most" needs 2 tools. The loop runs until the LLM has enough info to answer.

**Q: What happens if the loop hits 6 iterations?**  
A: We say: "I need more information. Please ask more specifically."

**Q: Why is the system prompt important?**  
A: It tells the LLM the rules. No inventing numbers, format currency correctly, stay read-only, etc.

**Q: Can I ask about weather?**  
A: Try it. The system prompt says: "If asked about non-financial topics, politely say you only answer questions about financial data."

---

## Files at a Glance

| File | Purpose |
|------|---------|
| `frontend/src/App.tsx` | React app. When you click Ask, calls `askAI()` function |
| `frontend/src/lib/api.ts` | Sends HTTP POST to backend |
| `backend/ai_assistant/views.py` | Main logic. Gets question, calls LLM, runs tools, returns answer |
| `backend/ai_assistant/tools.py` | 14 tool functions. Each one queries the database |
| `backend/ai_assistant/tool_schemas.py` | Descriptions of tools (what LLM sees) |
| `backend/ai_assistant/models.py` | AIRun model (logging) |
| `backend/core/models.py` | Customer, Invoice, Payment models (database schema) |

---

## Next Steps

This flow happens for EVERY question you ask:

1. Browser → Backend (Question)
2. Backend → LLM (Question + Tools)
3. LLM → Backend (Tool name + arguments)
4. Backend → Database (Query)
5. Database → Backend (Results)
6. Backend → LLM (Results)
7. LLM → Backend (Answer text)
8. Backend → Browser (Answer text)
9. Browser → You (Display answer)

That's it. That's the entire flow.

Now we can talk about specific parts you want to understand better.
