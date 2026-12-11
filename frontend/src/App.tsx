import { AppShell } from "./components/layout/AppShell";
import { AppProvider } from "./context/AppContext";
import { useApp } from "./context/useApp";
import { PhasePlaceholderPage } from "./pages/PhasePlaceholderPage";

function AppContent() {
  const { activeTab } = useApp();

  return (
    <AppShell>
      <PhasePlaceholderPage tab={activeTab} />
    </AppShell>
  );
}

export function App() {
  return (
    <AppProvider>
      <AppContent />
    </AppProvider>
  );
}

export default App;
