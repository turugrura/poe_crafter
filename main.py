import sys
from ui.app import PoEAutoCrafterApp

def main():
    try:
        app = PoEAutoCrafterApp()
        app.mainloop()
    except Exception as e:
        print(f"Failed to start application: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()
