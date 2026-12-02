"""Show the stored playlist to the local Windows user in a separate GUI process."""
import asyncio
import sys


async def request_approval(prompt: str) -> bool:
    if sys.platform != "win32":
        return False
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "youtube_mcp.windows_confirmation",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
    )
    try:
        await asyncio.wait_for(process.communicate(prompt.encode("utf-8")), timeout=300)
        return process.returncode == 0
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def show_dialog(prompt: str) -> bool:
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText

    root = tk.Tk()
    root.title("YouTube playlist approval")
    approved = False

    def approve():
        nonlocal approved
        approved = True
        root.destroy()

    ttk.Label(root, text="Review the playlist before approving creation.").pack(pady=8)
    details = ScrolledText(root, width=78, height=18, wrap="word")
    details.insert("1.0", prompt)
    details.configure(state="disabled")
    details.pack(fill="both", expand=True, padx=10)
    buttons = ttk.Frame(root)
    buttons.pack(pady=10)
    cancel = ttk.Button(buttons, text="Cancel", command=root.destroy)
    cancel.pack(side="left", padx=6)
    ttk.Button(buttons, text="Create private playlist", command=approve).pack(side="left")
    cancel.focus_set()
    root.bind("<Escape>", lambda _event: root.destroy())
    root.attributes("-topmost", True)
    root.mainloop()
    return approved


if __name__ == "__main__":
    raise SystemExit(0 if show_dialog(sys.stdin.buffer.read().decode("utf-8")) else 1)

