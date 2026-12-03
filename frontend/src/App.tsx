import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Admin from './pages/Admin'
import ChatMenu from './pages/ChatMenu'
import FeedbackPage from './pages/FeedbackPage'
import Landing from './pages/Landing'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/r/bella-casa" replace />} />
        <Route path="/r/:slug" element={<Landing />} />
        <Route path="/join" element={<Landing />} />
        <Route path="/menu/:slug" element={<ChatMenu />} />
        <Route path="/feedback/:slug" element={<FeedbackPage />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="*" element={<Navigate to="/r/bella-casa" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
