import { useState } from 'react';
import { Check, Clipboard, Keyboard, Monitor, MousePointer2 } from 'lucide-react';

const existing = '& ".\\.venv\\Scripts\\python.exe" desktop/install.py';
const fresh = [
  'python -m venv .venv',
  '& ".\\.venv\\Scripts\\python.exe" -m pip install -r backend/requirements.txt',
  existing,
].join('\n');
const remove = '& ".\\.venv\\Scripts\\python.exe" desktop/install.py --remove';

function CommandBlock({ title, command }) {
  const [status, setStatus] = useState('');
  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setStatus('Copied');
    } catch {
      setStatus('Select the command to copy it.');
    }
  }
  return <div className="wheel-command">
    <div className="wheel-command-heading"><strong>{title}</strong>
      <button type="button" className="glass-action" onClick={copy}>
        {status === 'Copied' ? <Check size={16} /> : <Clipboard size={16} />} {status === 'Copied' ? 'Copied' : 'Copy'}
      </button>
    </div>
    <pre tabIndex={0}><code>{command}</code></pre>
    {status && <p role="status" className="text-sm opacity-70">{status}</p>}
  </div>;
}

export default function WheelSetup() {
  return <section className="wheel-setup">
    <div className="wheel-setup-heading">
      <span className="feature-icon"><MousePointer2 size={22} /></span>
      <div><p className="eyebrow">Windows desktop</p><h1>Set up the action wheel</h1>
        <p>Open the action wheel from any Windows application without opening the website.</p></div>
    </div>
    <div className="wheel-setup-grid">
      <div className="glass-panel wheel-setup-card">
        <h2><Monitor size={20} /> Install once</h2>
        <p>Extract the Open-In project on Windows. Open PowerShell in the folder containing <code>backend</code> and <code>desktop</code>.</p>
        <CommandBlock title="If your Python environment is ready" command={existing} />
        <CommandBlock title="For a fresh project folder" command={fresh} />
        <p>The installer adds the Explorer entry and starts the shortcut helper at Windows sign-in. Keep the project folder in its original location.</p>
      </div>
      <div className="glass-panel wheel-setup-card">
        <h2><Keyboard size={20} /> Use the wheel</h2>
        <ol className="wheel-steps">
          <li>Press <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>O</kbd>.</li>
          <li>Choose an action, then select your file when prompted.</li>
          <li>If a file is already selected in Explorer, the wheel uses that file.</li>
        </ol>
        <p>Use arrow keys or the mouse wheel to move through actions. Press Enter to select or Esc to close.</p>
        <p>You can also right-click a file and choose <strong>Open-In action wheel</strong>. Windows 11 may show it under <strong>Show more options</strong>.</p>
        <CommandBlock title="Remove the Windows integration" command={remove} />
      </div>
    </div>
    <p className="wheel-setup-note">This setup is for Windows desktop. The browser cannot install the shortcut itself. If Ctrl+Alt+O is already in use, the helper will report the conflict.</p>
  </section>;
}
