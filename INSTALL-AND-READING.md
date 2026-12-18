# Open-In installation and reading

## Windows Explorer

After installing the Python dependencies in `.venv`, run from the project folder

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py
```

Press **Ctrl+Alt+O** from any Windows application to open the wheel. Choose an
action and select a file when prompted. If a file is selected in Explorer, the
wheel uses that file directly. The shortcut starts at
Windows sign-in for the current user. You can also right-click and choose
**Open-In action wheel**. Windows 11 may put it under **Show more options**.
The wheel runs with the local Python environment and can convert supported
files without starting the web server. Keep the project folder and its virtual
environment in the same location.

The wheel supports mouse hover, arrow keys, number keys, Enter, Escape and
scrolling. Choose **Choose files** to pick files before choosing an action.
If another application uses that shortcut, Windows may reject its registration.

To remove the Explorer entry

```powershell
& ".\.venv\Scripts\python.exe" desktop/install.py --remove
```

## Installed web app

Deploy over HTTPS or use localhost. Install Open-In from a supported browser.
After a successful online visit the production app shell can be opened offline.
The device PDF viewer uses the browser's local PDF support. Page view renders
on the Open-In server and needs a connection.

Android share targets and desktop file opening depend on browser and OS support.
On iPhone and iPad, browser-installed apps have limited share-target integration.
PDF processing and other server-backed operations still require the server.
Image editing and compression can run in the browser.

Explorer integration uses the standard context menu. A web app cannot replace
the Explorer menu or run a custom wheel over other apps.
