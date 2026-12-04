# PIVOT talk script (COMP 590H, Fri Dec 4, 12–3 PM slot)

Mason Mines and Yewon Song. The slot is 12 minutes **including 2 for questions**,
so we talk for 10 at most.
This script runs about **9.7 minutes** of speech (23 slides),
which leaves room for pauses and clicks.

The deck is `docs/slides/index.html` on branch `pivot/audience-pass`.
The same text is in the speaker notes: open the deck and press **N** for presenter view
(notes, next slide, timer). This file is generated from those notes by
`python3 pivot/build_talk_script.py`; edit the notes, then rerun it.

**Keys:** → / Space / click = next step · ← = back · N = presenter view ·
M = motion on/off.
Slide 6 has **1 click** and slide 8 has **4 clicks** and slide 17 has **1 click** before moving on.
To see every reveal at once (printing, checking), add `?clicks=all` to the URL.

## Who says what

| Part | Slides | Speaker | Time |
|---|---|---|---|
| 01 Introduction | 1–8 | Yewon | ~3:06 |
| 02 Experiments | 9–13 | Yewon | ~2:16 |
| 03 Results | 14–19 | Mason | ~2:45 |
| 04 Conclusion | 20–23 | Mason | ~1:33 |

Handoffs: Yewon → Mason at slide 14.

---
### 1 · Title (Yewon, ~12 s)
> Hi, I'm Yewon, and I'm Mason. Our project asks how reliable AI agents are on hard problems with one exact answer, and how much of that comes from the model versus the tools we give it.

### 2 · How this talk runs (Yewon, ~8 s)
> Throughout our presentation, we are going to touch on where this project idea came from, the experiments we conducted, the results we analyzed, and what conclusions we came to.


## 01 Introduction

### 3 · 01 Introduction (Yewon, ~3 s)
> Let's start with why we built this.

### 4 · Can AI get hard problems exactly right? (Yewon, ~25 s)
> Why build this? The exams we study for make a good test for AI: multi-step problems with one exact answer, where being wrong matters. So we wanted to know four things. Can strong models solve them exactly, every time? When they're right, is that the model itself, or the harness and tools around it? Are stronger models more reliable? And what does that reliability cost?

### 5 · Yewon wants to run a reactor (Yewon, ~40 s)
> Let's say, for example, I'm a trainee. To become a licensed reactor operator I have to pass the NRC's Generic Fundamentals Exam, which is basically a certification exam for individuals who are seeking to operate nuclear reactors in the US. Its thermodynamics section is mostly looking up steam properties in printed tables. So I ask a chatbot to write practice quizzes and learn the keys. To write a key, the model has to solve the problem. Before we tested, we didn't know how often it would get them wrong, so we measured it. From memory, about one key in three missed the exact answer. Most misses were only a few percent off, but an operator needs the exact number.

### 6 · Five kinds of question, one step to many (Yewon, ~30 s, **1 click**)
> What's on the exam? It's all steam going around a power plant: boiled in the reactor, through the turbine, back to water in the condenser, and pumped round again. The questions come in five kinds, from a one-step unit conversion to turbine and cycle questions that chain several lookups.
> **[click]** Answering from memory, models missed about one in six of the short kinds and six in ten of the long ones, because every guessed number makes the next step worse.

### 7 · Ask the same question, get a different key each time (Yewon, ~28 s)
> Here is one real held-out question: how much heat can a certain steam lose before droplets form? The right answer is 89.5, and the green band is our 1 percent tolerance. From memory, the two models answered anywhere from 60 to 90 and got it right three times out of six. With Python they got none of six; the closest was 92, about 3 percent off. Same question, a different answer each time.

### 8 · An agent with a steam tool, inside a code-graded benchmark (Yewon, ~40 s, **4 clicks**)
> Here's what we built, from the inside out. At the center is the language model, and it can be any model: our harness is model-agnostic.
> **[click]** the agent harness around it gives it a shell and Python.
> **[click]** our steam tool, which calculates steam values instead of recalling them.
> **[click]** around everything is our benchmark, PIE, for Physics-Informed Evals. It writes fresh exam questions and grades answers with code.
> **[click]** we test whether the tool raises accuracy and at what cost, expecting the smaller model to gain more. Our target was 95 percent; ideally 100, because every wrong key teaches a wrong answer.


## 02 Experiments

### 9 · 02 Experiments (Yewon, ~3 s)
> Now how we tested it.

### 10 · Same exam question, many varieties (Yewon, ~33 s)
> The exam's question bank is public, so a model may have memorized the printed answers. That's test-set contamination. So PIE turns each real question into new ones: new numbers, a new scenario, a follow-up after conditions change, or an inverse question that gives the answer and asks for the input. Every key is computed with physics code, so a model that memorized the printed answer, 506, gets them wrong. We built 27 templates and kept fresh questions aside as held-out sets.

### 11 · Four setups, from memory to a steam tool (Yewon, ~30 s)
> Every setup is the same agent with different tools. Memory only can just submit an answer. Plus Python adds a shell; that's our baseline. Plus steam tables adds the printed tables a human candidate gets. Plus steam tool is the baseline with our tool and a one-page instruction file. Comparing the last one to Python isolates the tool.

### 12 · One run of the steam tool (Yewon, ~35 s)
> Here's an example of a run with the tool. The question asks how far above boiling some steam is. The agent reads the tool's instruction file, asks the tool for the boiling point at that pressure, gets 465 degrees, subtracts it from 860, and submits 395. Then code checks it against the right answer and marks it correct. Every run works this way: a fresh container, five minutes, graded by code, and every step saved, which is where this trace comes from.

### 13 · Only the tools change (Yewon, ~35 s)
> We also made it fair. Across the top are the four setups, and the tools are the only thing that differs. Everything underneath is shared by all four: one merged harness, one budget, a fresh sandbox for every run, and a grader built on separate physics code from the tool, so the tool never grades itself. We checked every run for a steam library, and the held-out set ran once on frozen code.


## 03 Results

### 14 · 03 Results (~3 s)
> Ok, so now for some results.

### 15 · The tool helped 17 of 19 models (~50 s)
> Here are all the results on one chart. Again, our hypothesis was that the weaker the model, the more a dedicated steam tool would help. The top two rows are our main, pre-registered study: two GPT models using Kris's key on 20 held-out questions, three tries each. With Python only they got 70 and 73 percent; with our steam tool, 90 and 92, a gain of about 20 points. Below that, we ran seventeen more models from different labs as a quick test. The tool helped fifteen of them, often by thirty to sixty points, and the highlighted ones reached 95 to 100 percent, like a nine-billion-parameter Qwen model going from 55 to 100. The two at the bottom mostly never managed to call the tool.

### 16 · Four setups, four models, up close (~15 s)
> Here are four models up close, all four setups each. The pattern repeats on every model: memory and Python are close, the printed tables help, and the tool is best.

### 17 · Right letter, wrong number, until the tool (~35 s, **1 click**)
> The real exam is multiple choice, so we also graded it the way the exam does. Same question as before. The options are 50, 89, 115 and 128, so any answer from about 70 to 102 picks B, the right letter. From memory, three of six are exact but five of six pick B. With Python, none are exact, yet five of six still pick B.
> **[click]** with the steam tool, all six land on the key itself. Across all twenty questions, memory picks the right letter 88 percent of the time but gives the exact number only 71 percent; with the tool, 91 percent are exact.

### 18 · The tool costs less than tables, more than Python (~27 s)
> Cost, as tokens per correct answer. The tool costs more than Python alone, so we missed our token target. But the fair comparison is the printed tables, which is what a human gets: tables cost more than twice as much per correct answer.

### 19 · Follow-ups and inverse questions: the same gain (~35 s)
> Yewon also tested harder kinds of questions. A follow-up asks a second question about the same steam after a condition changes, and an inverse question gives the answer and asks for the input, so the agent has to work backwards. Keys are still computed by physics code. On held-out questions the tool raised accuracy by 15 to 22 points, about the same gain as the main result, and it reached 100 percent on inverse questions for both models. One caveat: she built these from four simpler lookup templates, so the totals aren't directly comparable to the main set.


## 04 Conclusion

### 20 · 04 Conclusion (~3 s)
> To wrap up.

### 21 · With the tool, Yewon's quizzes are right 9 times in 10 (~54 s)
> Back to Yewon. With the tool, the quizzes she studies from are right about nine times in ten instead of seven in ten, and the grader can flag a bad key before she ever sees it. Did we hit our target? No. We aimed for 95 and got 90 and 92, and the smaller model didn't gain more than the larger one, so our hypothesis isn't supported. What we learned: the misses weren't about physics. Since then we fixed the test and the agent's habits, and on 54 new questions the fixed agent was right 99 percent of the time with both models. Next, we run the best models for my NURETH paper in January. After that, the tool and grader go into CORA, a tutor for NC State's reactor course. Yewon, optional aside: "For the record, I would have passed."

### 22 · PIE next to frontier-lab benchmarks (~30 s)
> How does PIE compare to how frontier labs build benchmarks? On method we match good practice: questions a model can't have memorized, keys graded by code, a frozen held-out set, and every trace saved. Labs add scale, thousands of questions where we have twenty, expert review of each item, which would have caught our vague question, and human baselines. The takeaway: inside a fifty-topic benchmark our gain would move the average by less than half a point, and multiple choice would hide most misses, so a topic like this deserves its own exact score.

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
| Is 100% real? | It's on the practice questions the fixes were designed from (162 of 162 runs per model). On 54 fresh held-out questions (pre-registered) the fixed agent got 161 of 162 with both models, 99.4%. Its two misses were reasoning slips that no steam tool would catch. |

## Before Friday

- [ ] Each of us reads our slides aloud once and marks anything that doesn't sound like us.
- [ ] One timed run-through together (target ≤ 10:00).
- [ ] Yewon OKs telling the trainee story as herself (slide 5) and the optional line on slide 21.

