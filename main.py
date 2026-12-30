"""Start here: python main.py"""

from pathlib import Path

from compliance_quiz.menus import App

if __name__ == "__main__":
    try:
        App(Path(__file__).resolve().parent).run()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")
