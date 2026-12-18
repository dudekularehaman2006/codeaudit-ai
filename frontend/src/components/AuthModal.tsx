import { useState, type FormEvent } from "react"; // Modal form state
import { Loader2, X } from "lucide-react"; // Spinner & close icons
import { isSupabaseConfigured, supabase } from "../lib/supabase"; // Supabase client & config flag

interface AuthModalProps {
  open: boolean; // Controls modal visibility
  onClose: () => void; // Closes modal
  onSuccess: () => void; // Refreshes scans after successful login
}

/** Supabase email/password authentication modal with Demo Mode explanation fallback. */
export function AuthModal({ open, onClose, onSuccess }: AuthModalProps) {
  const [mode, setMode] = useState<"signin" | "signup">("signin"); // Active auth tab
  const [email, setEmail] = useState(""); // User email input
  const [password, setPassword] = useState(""); // User password input
  const [loading, setLoading] = useState(false); // Auth request spinner flag
  const [error, setError] = useState<string | null>(null); // Auth failure message
  const [info, setInfo] = useState<string | null>(null); // Sign-up confirmation message

  if (!open) return null; // Render nothing when closed

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!supabase) return;
    setLoading(true);
    setError(null);
    setInfo(null);

    try {
      if (mode === "signin") {
        const { error: authErr } = await supabase.auth.signInWithPassword({ email, password });
        if (authErr) throw authErr;
        onSuccess();
        onClose();
      } else {
        const { error: authErr } = await supabase.auth.signUp({ email, password });
        if (authErr) throw authErr;
        setInfo("Account created. Check your inbox if email verification is enabled, or sign in.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5 shadow-2xl">
        {/* Modal header */}
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
            {isSupabaseConfigured ? "Supabase Authentication" : "Demo Mode Active"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Show Demo Mode notice when Supabase keys are omitted */}
        {!isSupabaseConfigured ? (
          <div className="mt-3 space-y-2 text-xs text-[var(--text-secondary)]">
            <p>
              Supabase Auth environment variables are not set, so CodeAudit is running in{" "}
              <strong className="text-[var(--text-primary)]">Demo Mode</strong>.
            </p>
            <p className="text-[var(--text-muted)]">
              You can upload files, run audits, rectify issues, and export clean ZIP archives
              immediately.
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-4 space-y-3">
            {/* Sign In / Sign Up mode switcher */}
            <div className="flex rounded-lg border border-[var(--border)] bg-[var(--bg-app)] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setMode("signin")}
                className={`flex-1 rounded-md py-1.5 font-medium ${
                  mode === "signin"
                    ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-text)]"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setMode("signup")}
                className={`flex-1 rounded-md py-1.5 font-medium ${
                  mode === "signup"
                    ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-text)]"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                Sign Up
              </button>
            </div>

            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
            />
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg-app)] px-3 py-2 text-sm text-[var(--text-primary)] focus:border-[var(--border-strong)] focus:outline-none"
            />

            {error && <p className="text-xs text-rose-500">{error}</p>}
            {info && <p className="text-xs text-emerald-500">{info}</p>}

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-[var(--btn-primary-bg)] py-2 text-sm font-semibold text-[var(--btn-primary-text)] hover:bg-[var(--btn-primary-hover)] disabled:opacity-50"
            >
              {loading && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === "signin" ? "Sign In" : "Create Account"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
