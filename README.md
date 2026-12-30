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

## Limits

- This is a demo. It has no logins, so anyone can choose the HR menu.
- It runs on one computer, for one person at a time.
- The report is a general CSV. An HRIS import would need its columns mapped.
- All people and policies in `sample_data` are made up.

## Planned

- Use the Claude API to draft questions from a policy document. Drafts will go
  through the same human review step.

## How this was made

Built by Jess Tibbs with Claude, Anthropic's AI assistant. It started as a quiz
generator design for a college programming course. Claude wrote the first version
of the code and tests.
