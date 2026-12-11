import { AppShell } from "./components/layout/AppShell";
import { AppProvider } from "./context/AppContext";
import { useApp } from "./context/useApp";
import { CalculatorPage } from "./pages/CalculatorPage";
import { HoldingsPage } from "./pages/HoldingsPage";
import { OrdersPage } from "./pages/OrdersPage";

function AppContent() {
  const { activeTab } = useApp();

  return (
    <AppShell>
      {activeTab === "calculator" ? (
        <CalculatorPage />
      ) : activeTab === "holdings" ? (
        <HoldingsPage />
      ) : (
        <OrdersPage />
      )}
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
