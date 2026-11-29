import { Route, Routes } from "react-router-dom";
import Layout, { GuestRoute, ProtectedRoute } from "./components/Layout";
import BlockDetails from "./pages/BlockDetails";
import ContractHistory from "./pages/ContractHistory";
import Contracts from "./pages/Contracts";
import Dashboard from "./pages/Dashboard";
import Explorer from "./pages/Explorer";
import Landing from "./pages/Landing";
import Login from "./pages/Login";
import Mining from "./pages/Mining";
import NotFound from "./pages/NotFound";
import Profile from "./pages/Profile";
import Receive from "./pages/Receive";
import Register from "./pages/Register";
import Send from "./pages/Send";
import SettingsPage from "./pages/Settings";
import TransactionDetails from "./pages/TransactionDetails";
import Transactions from "./pages/Transactions";
import Validation from "./pages/Validation";
import WalletPage from "./pages/Wallet";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<GuestRoute><Login /></GuestRoute>} />
      <Route path="/register" element={<GuestRoute><Register /></GuestRoute>} />
      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/wallet" element={<WalletPage />} />
        <Route path="/send" element={<Send />} />
        <Route path="/receive" element={<Receive />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/transactions/:id" element={<TransactionDetails />} />
        <Route path="/mining" element={<Mining />} />
        <Route path="/explorer" element={<Explorer />} />
        <Route path="/explorer/blocks/:index" element={<BlockDetails />} />
        <Route path="/validation" element={<Validation />} />
        <Route path="/contracts" element={<Contracts />} />
        <Route path="/contracts/history" element={<ContractHistory />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
