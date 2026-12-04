import React, { createContext, useContext, useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';

const AuthContext = createContext();

export const useAuth = () => {
    return useContext(AuthContext);
};

// Set base URL for axios based on environment
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
axios.defaults.baseURL = API_URL;

export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [token, setToken] = useState(localStorage.getItem('tronix_token'));
    const [isLoading, setIsLoading] = useState(true);
    const [phonePrompt, setPhonePrompt] = useState({ open: false, required: false });
    const phonePromptResolverRef = useRef(null);
    const userRef = useRef(user);
    useEffect(() => {
        userRef.current = user;
    }, [user]);

    // Synchronize axios headers and load/verify user profile
    useEffect(() => {
        const loadUser = async () => {
            if (token) {
                // Ensure header is updated immediately before any API call
                axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
                localStorage.setItem('tronix_token', token);

                const storedUser = localStorage.getItem('tronix_user');
                if (storedUser) {
                    try {
                        const parsedUser = JSON.parse(storedUser);
                        setUser(parsedUser);
                    } catch (e) {
                        console.error("Failed to parse stored user:", e);
                    }
                }

                try {
                    // Verify token/fetch fresh profile
                    const response = await axios.get('/profile');
                    setUser(response.data);
                    localStorage.setItem('tronix_user', JSON.stringify(response.data));
                } catch (error) {
                    console.error("Failed to load user profile:", error);
                    if (error.response?.status === 401) {
                        const rfToken = localStorage.getItem('tronix_refresh_token');
                        if (rfToken) {
                            try {
                                const refreshRes = await axios.post(`/refresh?refresh_token=${encodeURIComponent(rfToken)}`);
                                if (refreshRes.data?.access_token) {
                                    const newAccess = refreshRes.data.access_token;
                                    setToken(newAccess);
                                    localStorage.setItem('tronix_token', newAccess);
                                    axios.defaults.headers.common['Authorization'] = `Bearer ${newAccess}`;
                                    const retryProfile = await axios.get('/profile');
                                    setUser(retryProfile.data);
                                    localStorage.setItem('tronix_user', JSON.stringify(retryProfile.data));
                                    setIsLoading(false);
                                    return;
                                }
                            } catch (rfErr) {
                                console.warn("Profile token refresh failed:", rfErr);
                            }
                        }
                        logout();
                    }
                }
            } else {
                delete axios.defaults.headers.common['Authorization'];
                localStorage.removeItem('tronix_token');
                localStorage.removeItem('tronix_refresh_token');
            }
            setIsLoading(false);
        };
        loadUser();
    }, [token]);

    const login = async (email, password, isAdmin = false) => {
        try {
            const formData = new URLSearchParams();
            formData.append('username', email);
            formData.append('password', password);
            
            const endpoint = isAdmin ? '/admin/login' : '/login';
            const response = await axios.post(endpoint, formData, {
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
            });
            
            if (response.data.status === 'otp_required') {
                return { success: true, otpRequired: true, email: response.data.email };
            }
            
            const { access_token, refresh_token, user_name, role, phone } = response.data;
            
            setToken(access_token);
            if (refresh_token) {
                localStorage.setItem('tronix_refresh_token', refresh_token);
            }
            const userData = { email, full_name: user_name, role, phone: phone || null };
            setUser(userData);
            localStorage.setItem('tronix_user', JSON.stringify(userData));
            
            return { success: true };
        } catch (error) {
            return { 
                success: false, 
                statusCode: error.response?.status,
                message: error.response?.data?.detail || "Login failed" 
            };
        }
    };

    const signup = async (userData) => {
        try {
            const response = await axios.post('/signup', userData);
            // Auto login after signup if the API returns a token, 
            // otherwise the user will redirect to login page.
            return { success: true, data: response.data };
        } catch (error) {
            return { 
                success: false, 
                message: error.response?.data?.detail || "Signup failed" 
            };
        }
    };

    const loginWithGoogle = async (credential) => {
        try {
            const response = await axios.post('/auth/google', { credential });
            const { access_token, refresh_token, user_name, role, email, phone } = response.data;
            
            setToken(access_token);
            if (refresh_token) {
                localStorage.setItem('tronix_refresh_token', refresh_token);
            }
            const userData = { email, full_name: user_name, role, phone: phone || null };
            setUser(userData);
            localStorage.setItem('tronix_user', JSON.stringify(userData));
            
            return { success: true, needsPhone: !phone };
        } catch (error) {
            return { 
                success: false, 
                message: error.response?.data?.detail || "Google Login failed" 
            };
        }
    };

    const loginWithOTPResponse = (otpResponseData) => {
        const { access_token, refresh_token, user_name, role, email, phone } = otpResponseData;
        setToken(access_token);
        if (refresh_token) {
            localStorage.setItem('tronix_refresh_token', refresh_token);
        }
        const userData = { email, full_name: user_name, role, phone: phone || null };
        setUser(userData);
        localStorage.setItem('tronix_user', JSON.stringify(userData));
    };

    const updateUserPhone = useCallback(async (rawPhone) => {
        const cleaned = String(rawPhone || '').trim();
        const digits = cleaned.replace(/\D/g, '');
        if (digits.length < 10) {
            return { success: false, message: 'Please enter a valid 10-digit mobile number.' };
        }

        const formatted = cleaned.startsWith('+') ? `+${digits}` : digits;
        try {
            const response = await axios.put('/profile', { phone: formatted });
            setUser(response.data);
            localStorage.setItem('tronix_user', JSON.stringify(response.data));
            return { success: true, user: response.data };
        } catch (error) {
            return {
                success: false,
                message: error.response?.data?.detail || 'Failed to save mobile number.',
            };
        }
    }, []);

    const requestPhoneNumber = useCallback(({ required = false } = {}) => {
        const activeUser = userRef.current;
        if (!activeUser || activeUser.phone || activeUser.role === 'admin' || activeUser.role === 'blog_author') {
            return Promise.resolve(true);
        }

        if (!required) {
            try {
                const skipKey = `tronix_phone_skipped_${activeUser.email || 'user'}`;
                if (sessionStorage.getItem(skipKey) === '1') {
                    return Promise.resolve(false);
                }
            } catch {
                // ignore storage issues
            }
        }

        if (phonePromptResolverRef.current) {
            phonePromptResolverRef.current(false);
            phonePromptResolverRef.current = null;
        }

        return new Promise((resolve) => {
            phonePromptResolverRef.current = resolve;
            setPhonePrompt({ open: true, required });
        });
    }, []);

    const completePhonePrompt = useCallback(async (rawPhone) => {
        const result = await updateUserPhone(rawPhone);
        if (result.success) {
            setPhonePrompt({ open: false, required: false });
            if (phonePromptResolverRef.current) {
                phonePromptResolverRef.current(true);
                phonePromptResolverRef.current = null;
            }
        }
        return result;
    }, [updateUserPhone]);

    const dismissPhonePrompt = useCallback(() => {
        const activeUser = userRef.current;
        if (!phonePrompt.required && activeUser?.email) {
            try {
                sessionStorage.setItem(`tronix_phone_skipped_${activeUser.email}`, '1');
            } catch {
                // ignore storage issues
            }
        }
        setPhonePrompt({ open: false, required: false });
        if (phonePromptResolverRef.current) {
            phonePromptResolverRef.current(false);
            phonePromptResolverRef.current = null;
        }
    }, [phonePrompt.required]);

    const logout = () => {
        if (phonePromptResolverRef.current) {
            phonePromptResolverRef.current(false);
            phonePromptResolverRef.current = null;
        }
        setPhonePrompt({ open: false, required: false });
        setToken(null);
        setUser(null);
        localStorage.removeItem('tronix_user');
        localStorage.removeItem('tronix_token');
        localStorage.removeItem('tronix_refresh_token');
        localStorage.removeItem('tronix365_cart');
        localStorage.removeItem('tronix365_wishlist');
        // Notify other tabs
        window.dispatchEvent(new Event('storage'));
    };

    const value = {
        user,
        token,
        isAuthenticated: !!user,
        isLoading,
        login,
        loginWithGoogle,
        signup,
        logout,
        setUser,
        loginWithOTPResponse,
        updateUserPhone,
        phonePrompt,
        requestPhoneNumber,
        completePhonePrompt,
        dismissPhonePrompt
    };

    return (
        <AuthContext.Provider value={value}>
            {!isLoading && children}
        </AuthContext.Provider>
    );
};
