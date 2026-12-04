import React, { useState, useEffect, useRef } from 'react';
import { Phone, X, ShieldCheck, ShoppingBag, Loader } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '../../context/AuthContext';

const MobileCaptureDialog = ({ user, isRequired, completePhonePrompt, dismissPhonePrompt }) => {
    const [phone, setPhone] = useState('');
    const [error, setError] = useState('');
    const [saving, setSaving] = useState(false);
    const inputRef = useRef(null);

    useEffect(() => {
        const timer = setTimeout(() => {
            inputRef.current?.focus();
        }, 80);
        return () => clearTimeout(timer);
    }, []);

    useEffect(() => {
        const onKeyDown = (e) => {
            if (e.key === 'Escape' && !saving) {
                dismissPhonePrompt();
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [saving, dismissPhonePrompt]);

    const handleSubmit = async (e) => {
        e.preventDefault();
        const digits = phone.replace(/\D/g, '');
        if (digits.length < 10) {
            setError('Please enter a valid 10-digit mobile number.');
            return;
        }

        setSaving(true);
        setError('');
        const res = await completePhonePrompt(phone);
        setSaving(false);

        if (res.success) {
            toast.success('Mobile number saved!');
        } else {
            setError(res.message || 'Could not save mobile number. Please try again.');
        }
    };

    return (
        <div
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
            role="dialog"
            aria-modal="true"
            aria-labelledby="mobile-capture-title"
        >
            <div className="relative w-full max-w-md rounded-2xl border border-white/15 bg-[#12121f] p-6 sm:p-7 shadow-2xl shadow-violet-950/40">
                <button
                    type="button"
                    onClick={dismissPhonePrompt}
                    disabled={saving}
                    aria-label="Close modal"
                    className="absolute right-4 top-4 rounded-lg p-1.5 text-gray-400 hover:bg-white/10 hover:text-white transition-colors cursor-pointer disabled:opacity-50"
                >
                    <X size={18} />
                </button>

                <div className="flex items-center gap-3 mb-4">
                    <div className="w-11 h-11 rounded-xl bg-tronix-primary/20 border border-tronix-primary/40 flex items-center justify-center text-tronix-primary shrink-0">
                        {isRequired ? <ShoppingBag size={22} /> : <Phone size={22} />}
                    </div>
                    <div>
                        <h2 id="mobile-capture-title" className="text-lg sm:text-xl font-bold text-white leading-tight">
                            {isRequired ? 'Add Mobile Number to Continue' : 'One Quick Step'}
                        </h2>
                        <p className="text-xs text-gray-400 mt-0.5">
                            Signed in as <span className="text-gray-200 font-medium">{user.full_name || user.email}</span>
                        </p>
                    </div>
                </div>

                <p className="text-sm text-gray-300 leading-relaxed mb-5">
                    {isRequired
                        ? 'Enter your 10-digit mobile number so our courier and support team can share delivery updates and assist with your order.'
                        : 'Add your mobile number for instant WhatsApp & SMS courier tracking and priority component support.'}
                </p>

                <form onSubmit={handleSubmit} className="space-y-4">
                    <div>
                        <label htmlFor="mobile-capture-input" className="block text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1.5">
                            Mobile Number
                        </label>
                        <div className="flex items-center rounded-xl border border-white/15 bg-white/5 focus-within:border-tronix-primary focus-within:ring-2 focus-within:ring-tronix-primary/30 transition-all overflow-hidden">
                            <span className="px-3.5 py-3 text-sm font-semibold text-gray-300 bg-white/5 border-r border-white/10 select-none">
                                +91
                            </span>
                            <input
                                ref={inputRef}
                                id="mobile-capture-input"
                                type="tel"
                                inputMode="numeric"
                                autoComplete="tel-national"
                                maxLength={15}
                                placeholder="9876543210"
                                value={phone}
                                onChange={(e) => {
                                    setPhone(e.target.value);
                                    if (error) setError('');
                                }}
                                className="w-full bg-transparent px-3.5 py-3 text-base sm:text-sm text-white placeholder-gray-500 focus:outline-none"
                                disabled={saving}
                            />
                        </div>
                        {error && <p className="mt-1.5 text-xs text-red-400">{error}</p>}
                    </div>

                    <button
                        type="submit"
                        disabled={saving}
                        className="w-full py-3 rounded-xl bg-tronix-primary hover:bg-violet-600 text-white font-bold text-sm shadow-lg shadow-violet-500/25 transition-all flex items-center justify-center gap-2 disabled:opacity-60 cursor-pointer"
                    >
                        {saving ? (
                            <>
                                <Loader size={16} className="animate-spin" />
                                <span>Saving...</span>
                            </>
                        ) : (
                            <span>{isRequired ? 'Save & Add to Cart' : 'Save & Continue'}</span>
                        )}
                    </button>

                    <button
                        type="button"
                        onClick={dismissPhonePrompt}
                        disabled={saving}
                        className="w-full py-2 rounded-xl text-xs font-medium text-gray-400 hover:text-white hover:bg-white/5 transition-colors cursor-pointer disabled:opacity-50"
                    >
                        {isRequired ? 'Cancel' : 'Skip for now'}
                    </button>
                </form>

                <div className="mt-4 pt-3 border-t border-white/10 flex items-center gap-2 text-[11px] text-gray-500">
                    <ShieldCheck size={14} className="text-emerald-400 shrink-0" />
                    <span>Used strictly for order updates, delivery coordination, and cart assistance.</span>
                </div>
            </div>
        </div>
    );
};

/**
 * Prompts Google OAuth / phone-less logged-in customers for their mobile number.
 * - Post-login mode (`required = false`): skippable once per session.
 * - Add-to-cart mode (`required = true`): captures phone before completing cart action.
 */
const MobileCaptureModal = () => {
    const { user, phonePrompt, completePhonePrompt, dismissPhonePrompt } = useAuth();

    if (!phonePrompt.open || !user) return null;

    return (
        <MobileCaptureDialog
            key={phonePrompt.required ? 'required' : 'optional'}
            user={user}
            isRequired={phonePrompt.required}
            completePhonePrompt={completePhonePrompt}
            dismissPhonePrompt={dismissPhonePrompt}
        />
    );
};

export default MobileCaptureModal;
