import { Navigate, Route, Routes } from "react-router-dom";
import { ReviewPage } from "./pages/ReviewPage";
import { QueuePage } from "./pages/QueuePage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/queue" replace />} />
      <Route path="/queue" element={<QueuePage />} />
      <Route path="/review/:documentId" element={<ReviewPage />} />
      <Route path="*" element={<Navigate to="/queue" replace />} />
    </Routes>
  );
}