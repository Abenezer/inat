import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { ReviewPage } from "./pages/ReviewPage";
import { QueuePage } from "./pages/QueuePage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/queue" replace />} />
      <Route path="/queue" element={<QueuePage />} />
      <Route path="/:documentId" element={<ReviewPage />} />
      {/* Legacy deep links from catch messages: /review/{id} → /{id} */}
      <Route
        path="/review/:documentId"
        element={<LegacyReviewRedirect />}
      />
      <Route path="*" element={<Navigate to="/queue" replace />} />
    </Routes>
  );
}

function LegacyReviewRedirect() {
  const { documentId = "" } = useParams();
  return <Navigate to={`/${documentId}`} replace />;
}