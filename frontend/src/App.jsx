import { Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import ErrorBoundary from './components/ErrorBoundary';
import { PageLoader } from './components/ui';
import { lazyPage } from './lib/lazyPage';

// Route-level code splitting: each page loads on demand instead of
// bloating the initial bundle (see vite.config.js manualChunks).
const Landing = lazyPage(() => import('./pages/Landing'));
const Login = lazyPage(() => import('./pages/Login'));
const Register = lazyPage(() => import('./pages/Register'));
const CitizenDashboard = lazyPage(() => import('./pages/CitizenDashboard'));
const SubmitProblem = lazyPage(() => import('./pages/SubmitProblem'));
const ProblemTrack = lazyPage(() => import('./pages/ProblemTrack'));
const ProblemsList = lazyPage(() => import('./pages/ProblemsList'));
const Notifications = lazyPage(() => import('./pages/Notifications'));
const MapView = lazyPage(() => import('./pages/MapView'));
const GovernmentDashboard = lazyPage(() => import('./pages/GovernmentDashboard'));
const GovAnalytics = lazyPage(() => import('./pages/GovAnalytics'));
const ImpactReports = lazyPage(() => import('./pages/ImpactReports'));
const PublicMap = lazyPage(() => import('./pages/PublicMap'));
const UniversityDashboard = lazyPage(() => import('./pages/UniversityDashboard'));
const TeamWorkspace = lazyPage(() => import('./pages/TeamWorkspace'));
const TeamCreate = lazyPage(() => import('./pages/TeamCreate'));
const ProposalEditor = lazyPage(() => import('./pages/ProposalEditor'));
const IndustryDashboard = lazyPage(() => import('./pages/IndustryDashboard'));
const CollaborationWorkspace = lazyPage(() => import('./pages/CollaborationWorkspace'));
const Profile = lazyPage(() => import('./pages/Profile'));
const ProfileSettings = lazyPage(() => import('./pages/ProfileSettings'));
const SolutionDetail = lazyPage(() => import('./pages/SolutionDetail'));
const NotFound = lazyPage(() => import('./pages/NotFound'));

/** Shows page errors, and clears them when the user opens another page. */
function PageErrors({ children }) {
  const { pathname } = useLocation();
  return <ErrorBoundary resetKey={pathname}>{children}</ErrorBoundary>;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<PageLoader />}>
        <PageErrors>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route
            path="/citizen/dashboard"
            element={
              <ProtectedRoute roles={['citizen']}>
                <CitizenDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/citizen/submit-problem"
            element={
              <ProtectedRoute roles={['citizen']}>
                <SubmitProblem />
              </ProtectedRoute>
            }
          />

          <Route
            path="/problems"
            element={
              <ProtectedRoute>
                <ProblemsList />
              </ProtectedRoute>
            }
          />
          <Route
            path="/problems/:id"
            element={
              <ProtectedRoute>
                <ProblemTrack />
              </ProtectedRoute>
            }
          />
          <Route
            path="/problems/:problemId/solutions/:solutionId"
            element={
              <ProtectedRoute>
                <SolutionDetail />
              </ProtectedRoute>
            }
          />
          <Route
            path="/map"
            element={
              <ProtectedRoute>
                <MapView />
              </ProtectedRoute>
            }
          />
          <Route
            path="/problems/map"
            element={
              <ProtectedRoute>
                <PublicMap />
              </ProtectedRoute>
            }
          />
          <Route
            path="/notifications"
            element={
              <ProtectedRoute>
                <Notifications />
              </ProtectedRoute>
            }
          />
          <Route
            path="/gov/dashboard"
            element={
              <ProtectedRoute roles={['government']}>
                <GovernmentDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/gov/post-problem"
            element={
              <ProtectedRoute roles={['government']}>
                <SubmitProblem />
              </ProtectedRoute>
            }
          />
          <Route
            path="/gov/analytics"
            element={
              <ProtectedRoute roles={['government']}>
                <GovAnalytics />
              </ProtectedRoute>
            }
          />
          <Route
            path="/gov/impact-reports"
            element={
              <ProtectedRoute roles={['government']}>
                <ImpactReports />
              </ProtectedRoute>
            }
          />

          <Route
            path="/university/dashboard"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <UniversityDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/teams/new"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <TeamCreate />
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/teams/:id"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <TeamWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/proposals/new"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <ProposalEditor />
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/proposals/:id"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <ProposalEditor />
              </ProtectedRoute>
            }
          />

          <Route
            path="/industry/dashboard"
            element={
              <ProtectedRoute roles={['industry']}>
                <IndustryDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/industry/collaborations/:id"
            element={
              <ProtectedRoute roles={['industry']}>
                <CollaborationWorkspace />
              </ProtectedRoute>
            }
          />

          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <Profile />
              </ProtectedRoute>
            }
          />

          <Route
            path="/settings"
            element={
              <ProtectedRoute>
                <ProfileSettings />
              </ProtectedRoute>
            }
          />

          <Route path="/404" element={<NotFound />} />
          <Route path="*" element={<Navigate to="/404" replace />} />
        </Routes>
        </PageErrors>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
