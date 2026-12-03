# PIVOT talk script (COMP 590H, Fri Dec 4, 12–3 PM slot)

Mason Mines and Yewon Song. The slot is 12 minutes **including 2 for questions**,
so we talk for 10 at most.
This script runs about **9.6 minutes** of speech (23 slides),
which leaves room for pauses and clicks.

The deck is `docs/slides/index.html` on branch `pivot/audience-pass`.
The same text is in the speaker notes: open the deck and press **N** for presenter view
(notes, next slide, timer). This file is generated from those notes by
`python3 pivot/build_talk_script.py`; edit the notes, then rerun it.

**Keys:** → / Space / click = next step · ← = back · N = presenter view ·
M = motion on/off.
Slide 6 has **4 clicks** and slide 15 has **1 click** before moving on.
To see every reveal at once (printing, checking), add `?clicks=all` to the URL.

## Who says what

| Part | Slides | Speaker | Time |
|---|---|---|---|
| 01 Introduction | 1–6 | Mason | ~2:15 |
| 02 Experiments | 7–11 | Yewon | ~2:23 |
| 03 Results | 12–18 | Mason (18 Yewon) | ~2:50 |
| 04 Conclusion | 19–23 | Mason | ~2:06 |

Handoffs: Mason → Yewon at slide 7, Yewon → Mason at slide 12, Mason → Yewon at slide 18, Yewon → Mason at slide 19.

---
### 1 · Title (~12 s)
> Hi, we're Mason and Yewon. Our project asks whether a coding agent gets nuclear exam questions right more often when it can call a steam-property tool, and what that costs.

### 2 · How this talk runs (~4 s)
> Four parts, about ten minutes.


## 01 Introduction

### 3 · 01 Introduction (~3 s)
> Let's start with a trainee.

### 4 · Yewon wants to run a reactor (~38 s)
> Meet trainee Yewon. To become a licensed reactor operator she has to pass the NRC's Generic Fundamentals Exam, and its thermodynamics section is mostly looking up steam properties in printed tables. She asks a chatbot to write practice quizzes and learns the keys. To write a key, the model has to solve the problem. Before we tested, we didn't know how often it would get them wrong, so we measured it. From memory, about one key in three missed the exact answer. Most misses were only a few percent off, but an operator needs the exact number, and on multi-step questions the misses get much bigger.

### 5 · Ask the same question, get a different key each time (~38 s)
> Here is one real held-out question: steam at 390 psia and 577 degrees, how much heat can it lose before droplets form? psia is absolute pressure. The key is 89.5, and the green band is our 1 percent tolerance. From memory, the two models answered anywhere from 60 to 90 and got it right three times out of six. With Python they got none of six; the closest was 92, about 3 percent off. Across all twenty questions, memory alone was within 1 percent 68 and 73 percent of the time, and within 5 percent about 85 to 90 percent of the time.

### 6 · An agent with a physics tool, inside a physics-graded benchmark (~40 s, **4 clicks**)
> Here's what we built, from the inside out. At the center is the language model.
> **[click]** the agent harness around it gives it a shell and Python.
> **[click]** our physics tool, which computes steam properties instead of recalling them.
> **[click]** around everything is our benchmark, PIE, for Physics-Informed Evals. It writes fresh exam questions and grades answers with physics code.
> **[click]** our question is whether the tool raises accuracy and at what cost. We expected the smaller model to gain more, and set a 95 percent target.


## 02 Experiments

### 7 · 02 Experiments (Yewon, ~3 s)
> Now how we tested it.

### 8 · Same exam question, many varieties (Yewon, ~33 s)
> The exam's question bank is public, so a model may have memorized the printed answers. That's test-set contamination. So PIE turns each real question into new ones: new numbers, a new scenario, a follow-up after conditions change, or an inverse question that gives the answer and asks for the input. Every key is computed with physics code, so a model that only remembers 506 gets them wrong. We built 27 templates and kept fresh questions aside as held-out sets.

### 9 · Four setups, from memory to a steam tool (Yewon, ~30 s)
> Every setup is the same agent with different tools. Memory only can just submit an answer. Plus Python adds a shell; that's our baseline. Plus steam tables adds the printed tables a human candidate gets. Plus steam tool is the baseline with our tool and a one-page instruction file. Comparing the last one to Python isolates the tool.

### 10 · One run of the steam tool (Yewon, ~42 s)
> Here's one real run with the tool. The question asks for the superheat of steam at 490 psia and 860 degrees. The agent reads the tool's instruction file, asks the tool for the boiling point at 490 psia, gets 465, subtracts, and submits 395. The grader checks it against the physics key and marks it correct. Every run works like this one: it's a Harbor task, a fresh Docker container with the agent installed, graded by code against the physics key, with a five-minute limit. Harbor saves the whole trajectory, which is where this trace comes from.

### 11 · Only the tools change (Yewon, ~35 s)
> This is how we kept it fair. On the left are the four setups, and the tools are the only thing that differs. Everything on the right is the same for all of them: one merged harness, one budget, a fresh sandbox for every run, and a grader that uses a different steam formulation from the tool, so the tool never grades itself. We checked every run for a steam library, and the held-out set ran once on frozen code.


## 03 Results

### 12 · 03 Results (~3 s)
> Here's what happened.

### 13 · The tool helped 17 of 19 models (~45 s)
> Here are all the results on one chart. The top two rows are our main, pre-registered study: two GPT models on 20 held-out questions, three tries each. With Python only they got 70 and 73 percent; with our steam tool, 90 and 92, a gain of about 20 points. Below that, we ran seventeen more models from different labs as a quick test. The tool helped fifteen of them, often by thirty to sixty points, and the highlighted ones reached 95 to 100 percent, like a nine-billion-parameter Qwen model going from 55 to 100. The two at the bottom mostly never managed to call the tool.

### 14 · Four setups, four models, up close (~15 s)
> Here are four models up close, all four setups each. The pattern repeats on every model: memory and Python are close, the printed tables help, and the tool is best.

### 15 · Right letter, wrong number (~32 s, **1 click**)
> The real exam is multiple choice, so we also graded it the way the exam does. Same question as before. The options are 50, 89, 115 and 128, so any answer from about 70 to 102 picks B, the right letter. With Python, the models got zero of six exact, but five of six would pick B.
> **[click]** across all twenty questions, graded like the exam, memory alone already passes, at 88 percent. The gap between the two dots is the right letter with the wrong number: 21 of 120 runs from memory, 3 with the tool.

### 16 · With the tool, every answer landed on the key (~10 s)
> Now the same question with the steam tool, at the bottom. All six runs land on the key, the exact number.

### 17 · The tool costs less than tables, more than Python (~30 s)
> Cost, as tokens per correct answer. The tool costs more than Python alone, so we missed our token target. But the fair comparison is the printed tables, which is what a human gets: tables cost more than twice as much per correct answer. Time per run was about the same everywhere.

### 18 · Follow-ups and inverse questions: the same gain (Yewon, ~35 s)
> I tested harder kinds of questions. A follow-up asks a second question about the same steam after a condition changes, and an inverse question gives the answer and asks for the input, so the agent has to work backwards. Keys are still computed by physics code. On held-out questions the tool raised accuracy by 15 to 22 points, about the same gain as the main result, and it reached 100 percent on inverse questions for both models. One caveat: I built these from four simpler lookup templates, so the totals aren't directly comparable to the main set.


## 04 Conclusion

### 19 · 04 Conclusion (~3 s)
> To wrap up.

### 20 · With the tool, Yewon's quizzes are right 9 times in 10 (~55 s)
> Back to Yewon. With the tool, the quizzes she studies from are right about nine times in ten instead of seven in ten, and the grader can flag a bad key before she ever sees it. Did we hit our target? No. We aimed for 95 and got 90 and 92, and the smaller model didn't gain more than the larger one, so our hypothesis isn't supported. What we learned: the misses weren't physics, and the tool helped fifteen of seventeen other models. Next, we fix the test and the agent's habits, check that on fresh held-out questions, and run the best models for my NURETH paper in January. After that, the tool and grader go into CORA, a tutor for NC State's reactor course. Yewon, optional aside: "For the record, I would have passed."

### 21 · Steam tables are a small slice. Why care? (~35 s)
> If steam tables are one topic in a big benchmark, does this matter? By weight, barely: in a fifty-topic benchmark, our twenty-point gain moves the average by less than half a point. That's the problem. Like multiple choice, an average hides imprecision. For an operator or a tutor, this slice is the whole job, and one wrong lookup feeds every later step. Two things carry over: given Python, two runs in three never used it, so knowing when to compute is a skill every agent needs, and the recipe works in any field with trusted physics code.

### 22 · PIE next to how frontier labs build benchmarks (~27 s)
> How does PIE compare to how frontier labs build benchmarks? On method we match good practice: questions a model can't have memorized, keys graded by code, a frozen held-out set, and every trace saved. Labs add scale, thousands of questions where we have twenty, expert review of each item, which would have caught our vague question, and human baselines. Because physics code writes our questions, scale is just compute for us.

### 23 · Questions (~6 s)
> Thanks. Happy to take questions. The writeup has every number and how to rerun it.

---

## Likely questions (short answers)

| Question | Answer |
|---|---|
| Wasn't the Python setup just timing out? | Six memory-only and Python runs hit our 30-second API timeout and count as wrong. Without them luna's gain is about 16 points instead of 20. We later reran with a patient client (no timeouts) and the gap was about 23 and 15 points. |
| Did you look at results before choosing the scoring rule? | No. Scoring (1% tolerance, physics key, no LLM judge) and the held-out set were fixed before the held-out run, on frozen, tagged code. |
| Is the tool really better than the printed tables? | Not clearly on accuracy: the difference is within the noise. It is clearly cheaper, less than half the tokens per correct answer. |
| Why only one model family? | The pre-registered study used one family for budget. A follow-up quick test on 17 other models (Claude, Qwen, DeepSeek, Llama, Grok and others; 20 practice questions, 1 try) found the tool helped 15 of them. |
| Could the tool and the grader agree by accident? | They use different formulations (IF97 in the tool, IAPWS-95 via CoolProp in the grader). Their largest disagreement on these questions is under 0.1%, far inside the 1% tolerance. |
| Are models really wrong 1 time in 3? | Only under our strict rule (within 1% of the exact key). Within 5% the memory-only answers were right 85–90% of the time; the typical miss was about 4% off. Multi-step questions (throttling, turbines) miss far more. |
| Would they pass the real (multiple-choice) exam? | Probably, from memory. Scored by the nearest printed option, memory-only was 85% (luna) and 92% (terra) on held-out questions, above the 80% passing bar. Exact answers (within 1%) are where they fall short and the tool matters. |
| What about the 2 percent question? | Its wording is ambiguous (percentage points vs relative). We scored it as written in the main study, then reworded it: the tool setup went from 0 of 6 to 6 of 6 on it. |

| Is 100% real? | It's on the practice questions the fixes were designed from (162 of 162 runs per model). A pre-registered check on 54 fresh held-out questions is running; say its result if it has finished. |

## Before Friday

- [ ] Each of us reads our slides aloud once and marks anything that doesn't sound like us.
- [ ] One timed run-through together (target ≤ 10:00).
- [ ] Yewon OKs the trainee joke and the optional line on slide 20.

