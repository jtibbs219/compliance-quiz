# Compliance Quiz Tool

HR teams need proof that employees read and understood a policy. This tool lets
HR review quiz questions, publish a quiz, grade it automatically, and export a
completion report that covers every employee, including those who haven't started.

**No question reaches an employee until a named person approves it.**

## Run it

You need Python 3.9 or newer. There is nothing else to install.

```
python main.py
```

Run the tests:

```
python -m unittest
```

## Try the demo

1. Choose **HR**, then **Load the sample quiz**.
2. Choose **Publish a quiz**. It refuses, because nothing has been reviewed.
3. Choose **Review draft questions** and compare each one with
   `sample_data/sample_policy.md`. One answer key is wrong on purpose.
4. Publish the quiz, go back, and take it as employee `E1001`.
5. Return to **HR** and choose **Create a completion report**.

### Fixing a wrong answer after publishing

Choose **Correct a published answer and regrade**. The tool shows whose pass or
fail status would change before anything is saved. It keeps the original scores
and logs who made the correction, when, and why.

## How it's organized

| File | Job |
|---|---|
| `models.py` | Questions, quizzes, results, and the approval rules |
| `grading.py` | Scores, letter grades, pass or fail |
| `storage.py` | Saves and loads JSON files |
| `reports.py` | Reads the roster and writes the CSV report |
| `menus.py` | Everything the user sees and types |

## Decisions I made

- **A wrong answer key means everyone gets regraded.** If HR made the mistake,
  employees shouldn't have to retake the quiz to get the right score. The
  original scores are kept, along with who made the correction, when, and why.
- **You can lose a pass.** If someone only passed because the answer key was
  wrong, they go back to Failed and need to retake the quiz. The report should
  show who knows the actual policy.

## Problems I found while testing

- **A corrected answer was still marked wrong.** I fixed an answer during
  review, took the quiz, and got that question wrong anyway. The likely cause
  was the review menu: "A" meant approve, but it was also an answer choice. The
  menu now uses numbers and shows the saved answer after each approval.
- **The report didn't show my new score.** After a regrade, it said "regraded"
  but the score was the same. It was using the first passing attempt instead of
  the best one. It now uses the highest score and shows the score from before
  the regrade. There's a test for this so it doesn't come back.

## Limits

- This is a demo. It has no logins, so anyone can choose the HR menu.
- It runs on one computer, for one person at a time.
- The report is a general CSV. An HRIS import would need its columns mapped.
- All people and policies in `sample_data` are made up.

## Planned

- Use the Claude API to draft questions from a policy document. Drafts will go
  through the same human review step.

## How this was made

I built this with Claude, Anthropic's AI assistant. It started as a quiz
generator design for a college programming course, and I turned it into a
compliance training tool because I work in HR systems. Claude wrote the code
and automated tests. I made the decisions above, tested the tool by hand, and
found the problems listed here.
