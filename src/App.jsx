import React from 'react';
import { Toaster } from 'react-hot-toast';
import { BrowserRouter as Router, Routes, Route, useLocation, useParams, Navigate, Link } from 'react-router-dom';
import Navbar from './components/layout/Navbar';
import Footer from './components/layout/Footer';
import SEO from './components/common/SEO';

// Fallback redirects for legacy or canonical /products URLs with query preservation
const ProductsRedirect = () => {
  const location = useLocation();
  return <Navigate to={`/shop${location.search}`} replace />;
};

const ProductRedirect = () => {
  const { slug } = useParams();
  return <Navigate to={`/product/${slug}`} replace />;
};
const Home = React.lazy(() => import('./pages/Home'));
const Login = React.lazy(() => import('./pages/Login'));
const Signup = React.lazy(() => import('./pages/Signup'));
const UserDashboard = React.lazy(() => import('./pages/UserDashboard'));
const AdminDashboard = React.lazy(() => import('./pages/AdminDashboard'));
const Shop = React.lazy(() => import('./pages/Shop'));
const ProductDetails = React.lazy(() => import('./pages/ProductDetails'));
const Cart = React.lazy(() => import('./pages/Cart'));
const Checkout = React.lazy(() => import('./pages/Checkout'));
const Wishlist = React.lazy(() => import('./pages/Wishlist'));
const OrderDetails = React.lazy(() => import('./pages/OrderDetails'));
const Categories = React.lazy(() => import('./pages/Categories'));
const PaymentStatus = React.lazy(() => import('./pages/PaymentStatus'));
const TowerOrdersPage = React.lazy(() => import('./pages/TowerOrdersPage'));
const Blogs = React.lazy(() => import('./pages/Blogs'));
const BlogPost = React.lazy(() => import('./pages/BlogPost'));
const BlogStudio = React.lazy(() => import('./pages/BlogStudio'));


// Lazy load InfoPages
const About = React.lazy(() => import('./pages/InfoPages').then(module => ({ default: module.About })));
const Contact = React.lazy(() => import('./pages/InfoPages').then(module => ({ default: module.Contact })));
const Terms = React.lazy(() => import('./pages/InfoPages').then(module => ({ default: module.Terms })));
const Privacy = React.lazy(() => import('./pages/InfoPages').then(module => ({ default: module.Privacy })));
const ReturnRefund = React.lazy(() => import('./pages/InfoPages').then(module => ({ default: module.ReturnRefund })));

import { CartProvider } from './context/CartContext';
import { WishlistProvider } from './context/WishlistContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { CartAnimationProvider } from './context/CartAnimationContext';
import ProtectedRoute from './components/auth/ProtectedRoute';
import MobileCaptureModal from './components/auth/MobileCaptureModal';
import PageTransition from './components/common/PageTransition';
import { AnimatePresence } from 'framer-motion';
import { useEffect, useRef } from 'react';
// import { MaintenanceModal } from './components/common/MaintenanceNotice'; // Commented out for live ordering
import GoogleCustomerReviewsBadge from './components/GoogleCustomerReviewsBadge';
import { trackPageView } from './utils/analytics';
// import { Agentation } from 'agentation';

// Wrapper to scroll to top on route change
const ScrollToTop = () => {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    if (!hash) {
      window.scrollTo(0, 0);
    }
  }, [pathname, hash]);
  return null;
};

// Tracks SPA route changes after initial page load without duplicating initial tag hit
const AnalyticsTracker = () => {
  const { pathname, search } = useLocation();
  const isInitialLoad = useRef(true);

  useEffect(() => {
    if (isInitialLoad.current) {
      isInitialLoad.current = false;
      return;
    }

    const timer = setTimeout(() => {
      trackPageView({
        path: `${pathname}${search}`,
        title: document.title,
        location: window.location.href,
      });
    }, 0);

    return () => clearTimeout(timer);
  }, [pathname, search]);

  return null;
};

// Sleek loading fallback for lazy routes
const PageLoader = () => (
  <div className="min-h-screen bg-tronix-bg flex items-center justify-center">
    <div className="animate-spin rounded-full h-10 w-10 border-t-2 border-b-2 border-tronix-primary"></div>
  </div>
);

// Placeholder pages to prevent crash
const Placeholder = ({ title }) => (
  <div className="min-h-screen pt-20 flex items-center justify-center text-white">
    <h1 className="text-3xl font-bold">{title} Page (Coming Soon)</h1>
  </div>
);

// Robust basename detection for subdirectory deployment or root domain access
const getBasename = () => {
  if (typeof window !== 'undefined') {
    // If we're on a path starting with /e-commerse, use /e-commerse
    if (window.location.pathname.startsWith('/e-commerse')) {
      return '/e-commerse';
    }
    // If accessed directly at domain root (e.g. /product/..., /shop, etc.)
    return '';
  }
  let base = import.meta.env.BASE_URL || '/';
  return base.replace(/\/$/, '');
};

const basename = getBasename();

function App() {
  return (
    <Router basename={basename}>
      <AuthProvider>
        <CartProvider>
          <WishlistProvider>
            <CartAnimationProvider>
              <AppContent />
            </CartAnimationProvider>
          </WishlistProvider>
        </CartProvider>
      </AuthProvider>
    </Router>
  );
}

const AppContent = () => {
  const location = useLocation();
  const { user, isLoading, requestPhoneNumber } = useAuth();
  const isExcludedPage = location.pathname === '/login' || location.pathname === '/signup';
  const isStaffOrAuthPage =
    isExcludedPage ||
    location.pathname.startsWith('/admin') ||
    location.pathname.startsWith('/blog-studio') ||
    location.pathname.startsWith('/blogs/studio');

  // Prompt Google OAuth / phone-less customers once per session (skippable)
  useEffect(() => {
    if (
      !isLoading &&
      user &&
      !user.phone &&
      user.role !== 'admin' &&
      user.role !== 'blog_author' &&
      !isStaffOrAuthPage
    ) {
      const timer = setTimeout(() => {
        requestPhoneNumber({ required: false });
      }, 350);
      return () => clearTimeout(timer);
    }
  }, [isLoading, user, isStaffOrAuthPage, requestPhoneNumber]);

  return (
    <>
      <ScrollToTop />
      <AnalyticsTracker />
      {/* Maintenance Notice Modal (Commented out for live ordering; re-enable when maintenance is required) */}
      {/* <MaintenanceModal 
        isOpen={showMaintenanceModal} 
        onClose={handleCloseMaintenanceModal} 
      /> */}
      <div className="min-h-screen bg-tronix-bg text-tronix-text font-sans selection:bg-tronix-primary selection:text-white flex flex-col">
        {!isExcludedPage && <Navbar />}
        <main className="flex-grow overflow-hidden">
          <React.Suspense fallback={<PageLoader />}>
            <AnimatePresence mode="wait">
              <Routes location={location} key={location.pathname}>
              <Route path="/" element={<PageTransition><Home /></PageTransition>} />
              <Route path="/shop" element={<PageTransition><Shop /></PageTransition>} />
              <Route path="/products" element={<ProductsRedirect />} />
              <Route path="/product/:slug" element={<PageTransition><ProductDetails /></PageTransition>} />
              <Route path="/products/:slug" element={<ProductRedirect />} />
              <Route path="/categories" element={<PageTransition><Categories /></PageTransition>} />
              <Route path="/category/:category" element={<PageTransition><Shop /></PageTransition>} />
              <Route path="/tower-orders" element={<PageTransition><TowerOrdersPage /></PageTransition>} />
              <Route path="/blogs" element={<PageTransition><Blogs /></PageTransition>} />
              <Route path="/blog" element={<Navigate to="/blogs" replace />} />
              <Route path="/blog-studio" element={<PageTransition><BlogStudio /></PageTransition>} />
              <Route path="/blogs/studio" element={<PageTransition><BlogStudio /></PageTransition>} />
              <Route path="/blog/dashboard" element={<Navigate to="/blog-studio" replace />} />
              <Route path="/blog/:slug" element={<PageTransition><BlogPost /></PageTransition>} />
              <Route path="/cart" element={<PageTransition><Cart /></PageTransition>} />
              <Route path="/checkout" element={
                <ProtectedRoute>
                  <PageTransition><Checkout /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/wishlist" element={<PageTransition><Wishlist /></PageTransition>} />
              <Route path="/signup" element={<PageTransition><Signup /></PageTransition>} />
              <Route path="/login" element={<PageTransition><Login /></PageTransition>} />
              <Route path="/dashboard" element={
                <ProtectedRoute>
                  <PageTransition><UserDashboard /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/order/:id" element={
                <ProtectedRoute>
                  <PageTransition><OrderDetails /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/orders/:id" element={
                <ProtectedRoute>
                  <PageTransition><OrderDetails /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/orders" element={
                <ProtectedRoute>
                  <PageTransition><UserDashboard /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/admin" element={
                <ProtectedRoute adminOnly={true}>
                  <PageTransition><AdminDashboard /></PageTransition>
                </ProtectedRoute>
              } />
              <Route path="/about" element={<PageTransition><About /></PageTransition>} />
              <Route path="/contact" element={<PageTransition><Contact /></PageTransition>} />
              <Route path="/payment/success" element={<PageTransition><PaymentStatus /></PageTransition>} />
              <Route path="/payment/failure" element={<PageTransition><PaymentStatus /></PageTransition>} />
              <Route path="/terms" element={<PageTransition><Terms /></PageTransition>} />
              <Route path="/privacy" element={<PageTransition><Privacy /></PageTransition>} />
              <Route path="/return-refund" element={<PageTransition><ReturnRefund /></PageTransition>} />
              <Route path="*" element={
                <PageTransition>
                  <SEO 
                    title="Page Not Found" 
                    description="The page you're looking for doesn't exist or has been moved. Browse our electronics store for Arduino, ESP32, sensors, and more."
                    noindex={true}
                  />
                  <div className="min-h-screen pt-24 flex flex-col items-center justify-center text-white">
                    <h1 className="text-4xl font-bold mb-4">Page Not Found</h1>
                    <p className="text-gray-400 mb-8">The page you're looking for doesn't exist or has been moved.</p>
                    <Link to="/" className="bg-tronix-primary hover:bg-violet-600 text-white font-bold px-6 py-3 rounded-lg transition-colors">
                      Return to Home
                    </Link>
                  </div>
                </PageTransition>
              } />
              </Routes>
            </AnimatePresence>
          </React.Suspense>
        </main>
        {!isExcludedPage && <Footer />}
        <MobileCaptureModal />
        <GoogleCustomerReviewsBadge position="BOTTOM_LEFT" region="IN" />
        <Toaster position="bottom-right" toastOptions={{
          style: {
            background: '#1a1a2e',
            color: '#fff',
            border: '1px solid rgba(255,255,255,0.1)'
          }
        }} />
        {/* <Agentation /> */}
      </div>
    </>
  );
};

export default App;
