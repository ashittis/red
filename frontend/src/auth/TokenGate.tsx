import { useState, type FormEvent } from "react";
import { api, setToken } from "../api/client";
import { Button } from "../components/ui/button";
import RedLogo from "../components/RedLogo";

// Paste-token login. The strategist pastes the shared API_AUTH_TOKEN once; it's
// kept in localStorage and sent on every request.
export default function TokenGate({ onAuthed }: { onAuthed: () => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ok = await api.validateToken(value.trim());
      if (!ok) {
        setError("That token was rejected. Check API_AUTH_TOKEN on the server.");
        return;
      }
      setToken(value.trim());
      onAuthed();
    } catch {
      setError("Couldn't reach the API. Is the backend running on :8000?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid h-dvh md:grid-cols-2 bg-background">
      {/* left aurora panel */}
      <div className="login-aurora hidden md:flex flex-col justify-between p-10 text-white">
        <div className="flex items-center gap-2.5">
          <RedLogo className="h-9 w-9" />
          <span className="font-display text-xl font-semibold">RED</span>
        </div>
        <div>
          <h2 className="font-display text-white text-[28px] leading-tight font-semibold">DMK Strategy Desk</h2>
          <p className="mt-2 text-[13px] text-white/70 max-w-sm">
            Draft political strategy before it's public. Internal war-room — keep the token private.
          </p>
        </div>
        <p className="text-[11px] text-white/50">RED · narrative intelligence pipeline</p>
      </div>

      {/* right form */}
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm">
          <div className="md:hidden mb-6 flex items-center gap-2.5">
            <RedLogo className="h-9 w-9" />
            <span className="font-display text-xl font-semibold text-foreground">RED</span>
          </div>
          <h1 className="text-foreground">Enter the war room</h1>
          <p className="mt-1 text-[13px] text-muted-foreground">Paste the shared access token to continue.</p>

          <label className="mt-6 mb-1 block text-[12px] font-medium text-foreground">Access token</label>
          <input
            type="password"
            autoFocus
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="Paste the shared API token"
            className="w-full rounded-md border border-border bg-card px-3 py-2 text-[13px] text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
          {error && <p className="mt-2 text-[12px] text-danger">{error}</p>}
          <Button type="submit" disabled={busy || !value.trim()} className="mt-5 w-full" size="lg">
            {busy ? "Checking…" : "Enter war room"}
          </Button>
        </form>
      </div>
    </div>
  );
}
