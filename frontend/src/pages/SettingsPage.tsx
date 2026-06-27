import { clearToken, getToken } from "../api/client";
import { useTheme } from "../theme/ThemeProvider";
import { PageHeader } from "../components/StatCard";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Switch } from "../components/ui/switch";

export default function SettingsPage() {
  const token = getToken();
  const masked = token ? `${token.slice(0, 4)}••••••${token.slice(-2)}` : "(none)";
  const { theme, toggle } = useTheme();

  return (
    <div className="p-4 sm:p-6 space-y-5">
      <PageHeader title="Settings" subtitle="Session and access." />

      <div className="grid grid-cols-1 gap-4 max-w-md">
        <Card>
          <CardHeader>
            <CardTitle className="text-[13px]">API token</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-[12px] text-muted-foreground">The shared bearer token this session uses. Stored only in your browser.</p>
            <div className="mt-3 rounded-md bg-secondary px-3 py-2 font-mono text-[13px] text-foreground">{masked}</div>
            <Button
              variant="destructive"
              className="mt-4"
              onClick={() => {
                clearToken();
                window.dispatchEvent(new Event("red-unauthorized"));
              }}
            >
              Clear token &amp; sign out
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-[13px]">Appearance</CardTitle>
          </CardHeader>
          <CardContent>
            <label className="flex items-center justify-between gap-3">
              <span className="text-[13px] text-foreground">Dark mode</span>
              <Switch checked={theme === "dark"} onCheckedChange={toggle} />
            </label>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
