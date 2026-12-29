import { Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/ProtectedRoute';
import ErrorBoundary from './components/ErrorBoundary';
import { PageLoader } from './components/ui';
import { lazyPage } from './lib/lazyPage';
import { useOfficer } from './lib/useOfficer';
import GovFrame from './components/gov/GovFrame';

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
const CollegeFaculty = lazyPage(() => import('./pages/university/CollegeFaculty'));
const Insights = lazyPage(() => import('./pages/Insights'));
const ReviewColleges = lazyPage(() => import('./pages/ReviewColleges'));
const CollegeStudents = lazyPage(() => import('./pages/university/CollegeStudents'));
const TeamWorkspace = lazyPage(() => import('./pages/TeamWorkspace'));
const TeamCreate = lazyPage(() => import('./pages/TeamCreate'));
const ProposalEditor = lazyPage(() => import('./pages/ProposalEditor'));
const IndustryDashboard = lazyPage(() => import('./pages/IndustryDashboard'));
const CollaborationWorkspace = lazyPage(() => import('./pages/CollaborationWorkspace'));
const Profile = lazyPage(() => import('./pages/Profile'));
const ProfileSettings = lazyPage(() => import('./pages/ProfileSettings'));
const SolutionDetail = lazyPage(() => import('./pages/SolutionDetail'));
const OfficerDashboard = lazyPage(() => import('./pages/officer/OfficerDashboard'));
const OfficerAnalytics = lazyPage(() => import('./pages/officer/OfficerAnalytics'));
const OfficerTeam = lazyPage(() => import('./pages/officer/OfficerTeam'));
const OfficerStaff = lazyPage(() => import('./pages/officer/OfficerStaff'));
const OfficerGrievances = lazyPage(() => import('./pages/officer/OfficerGrievances'));
const OfficerGrievanceDetail = lazyPage(() => import('./pages/officer/OfficerGrievanceDetail'));
const NotFound = lazyPage(() => import('./pages/NotFound'));

/** District/state logins get the all-complaints dashboard; officers go to their own office. */
function GovHome() {
  const { officer, loading } = useOfficer();
  if (loading) return <PageLoader />;
  if (!officer) return <GovernmentDashboard />;
  // Analytics-only officers (the Chief Minister) have no complaint list to open.
  const listable = officer.permissions?.includes('VIEW_COMPLAINT');
  return <Navigate to={listable ? '/officer/dashboard' : '/officer/analytics'} replace />;
}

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
                <GovFrame><CitizenDashboard /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/citizen/submit-problem"
            element={
              <ProtectedRoute roles={['citizen']}><GovFrame><SubmitProblem /></GovFrame></ProtectedRoute>
            }
          />

          <Route
            path="/problems"
            element={
              <ProtectedRoute><GovFrame><ProblemsList /></GovFrame></ProtectedRoute>
            }
          />
          <Route
            path="/problems/:id"
            element={
              <ProtectedRoute>
                <GovFrame><ProblemTrack /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/problems/:problemId/solutions/:solutionId"
            element={
              <ProtectedRoute>
                <GovFrame><SolutionDetail /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/map"
            element={
              <ProtectedRoute><GovFrame><MapView /></GovFrame></ProtectedRoute>
            }
          />
          <Route
            path="/problems/map"
            element={
              <ProtectedRoute>
                <GovFrame><PublicMap /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/notifications"
            element={
              <ProtectedRoute><GovFrame><Notifications /></GovFrame></ProtectedRoute>
            }
          />
          <Route
            path="/gov/dashboard"
            element={
              <ProtectedRoute roles={['government']}>
                <GovHome />
              </ProtectedRoute>
            }
          />
          <Route path="/officer/dashboard" element={<ProtectedRoute roles={['government']}><OfficerDashboard /></ProtectedRoute>} />
          <Route path="/officer/analytics" element={<ProtectedRoute roles={['government']}><OfficerAnalytics /></ProtectedRoute>} />
          <Route path="/officer/team" element={<ProtectedRoute roles={['government']}><OfficerTeam /></ProtectedRoute>} />
          <Route path="/officer/staff" element={<ProtectedRoute roles={['government']}><OfficerStaff /></ProtectedRoute>} />
          <Route path="/officer/grievances" element={<ProtectedRoute roles={['government']}><OfficerGrievances /></ProtectedRoute>} />
          <Route path="/officer/grievances/:id" element={<ProtectedRoute roles={['government']}><OfficerGrievanceDetail /></ProtectedRoute>} />
          <Route
            path="/gov/post-problem"
            element={
              <ProtectedRoute roles={['government']}><GovFrame><SubmitProblem /></GovFrame></ProtectedRoute>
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
                <GovFrame><UniversityDashboard /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/faculty"
            element={
              <ProtectedRoute roles={['university_admin']}>
                <GovFrame><CollegeFaculty /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/insights"
            element={
              <ProtectedRoute>
                <GovFrame><Insights /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/review/colleges"
            element={
              <ProtectedRoute>
                <GovFrame><ReviewColleges /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/students"
            element={
              <ProtectedRoute roles={['faculty', 'university_admin']}>
                <GovFrame><CollegeStudents /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/teams/new"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <GovFrame><TeamCreate /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/teams/:id"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <GovFrame><TeamWorkspace /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/proposals/new"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <GovFrame><ProposalEditor /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/university/proposals/:id"
            element={
              <ProtectedRoute roles={['university_admin', 'student', 'faculty']}>
                <GovFrame><ProposalEditor /></GovFrame>
              </ProtectedRoute>
            }
          />

          <Route
            path="/industry/dashboard"
            element={
              <ProtectedRoute roles={['industry']}>
                <GovFrame><IndustryDashboard /></GovFrame>
              </ProtectedRoute>
            }
          />
          <Route
            path="/industry/collaborations/:id"
            element={
              <ProtectedRoute roles={['industry']}>
                <GovFrame><CollaborationWorkspace /></GovFrame>
              </ProtectedRoute>
            }
          />

          <Route
            path="/profile"
            element={
              <ProtectedRoute><GovFrame><Profile /></GovFrame></ProtectedRoute>
            }
          />

          <Route
            path="/settings"
            element={
              <ProtectedRoute><GovFrame><ProfileSettings /></GovFrame></ProtectedRoute>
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
