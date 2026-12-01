import React, { useState, useEffect } from 'react';
import { useSearchParams, Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { 
    CheckCircle, 
    XCircle, 
    ArrowLeft, 
    RefreshCw, 
    ShoppingBag, 
    Package, 
    Calendar, 
    MapPin, 
    CreditCard,
    AlertCircle,
    AlertTriangle,
    Ban,
    Loader
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useCart } from '../context/CartContext';
import client from '../api/client';
import { getImageUrl } from '../utils/imageUtils';
import GoogleCustomerReviewsOptIn from '../components/GoogleCustomerReviewsOptIn';
import { formatOrderDateTime } from '../utils/orderUtils';
import { trackPurchase } from '../utils/analytics';

const PaymentStatus = () => {
    const [searchParams] = useSearchParams();
    const txnid = searchParams.get('txnid');
    const statusParam = (searchParams.get('status') || '').toLowerCase();
    const reasonParam = searchParams.get('reason') || '';
    const navigate = useNavigate();
    const { clearCart } = useCart();

    const [order, setOrder] = useState(null);
    const [loadingOrder, setLoadingOrder] = useState(true);
    const [retrying, setRetrying] = useState(false);

    // Determine status based on URL path & query parameters
    const isSuccess = window.location.pathname.includes('success');
    const isBounced = !isSuccess && (order?.status === 'payment_bounced' || statusParam.includes('bounce'));
    const isCancelled = !isSuccess && (order?.status === 'payment_cancelled' || statusParam.includes('cancel'));

    // Fetch order details by Transaction ID
    useEffect(() => {
        const fetchOrderDetails = async () => {
            if (!txnid) {
                setLoadingOrder(false);
                return;
            }
            try {
                const response = await client.get(`/orders/transaction/${txnid}`);
                setOrder(response.data);
            } catch (err) {
                console.error("Error fetching order:", err);
            } finally {
                setLoadingOrder(false);
            }
        };

        fetchOrderDetails();
    }, [txnid]);

    // Clear cart & track confirmed purchase conversion (deduplicated by txnid)
    useEffect(() => {
        if (isSuccess) {
            clearCart();
        }
    }, [isSuccess]);

    useEffect(() => {
        if (isSuccess && order) {
            trackPurchase(order);
        }
    }, [isSuccess, order]);

    // Handle Payment Retry
    const handleRetryPayment = async () => {
        if (!order) return;
        setRetrying(true);
        try {
            // 1. Request new PayU parameters and hash
            const response = await client.post(`/payment/retry/${order.id}`);
            const data = response.data;

            toast.success("Initiating secure payment retry...");

            // 2. Create hidden form and submit to PayU
            const form = document.createElement('form');
            form.action = data.action;
            form.method = 'POST';

            const params = {
                key: data.key,
                txnid: data.txnid,
                amount: data.amount,
                productinfo: data.productinfo,
                firstname: data.firstname,
                email: data.email,
                phone: data.phone,
                surl: data.surl,
                furl: data.furl,
                hash: data.hash
            };

            for (const key in params) {
                const input = document.createElement('input');
                input.type = 'hidden';
                input.name = key;
                input.value = params[key];
                form.appendChild(input);
            }

            document.body.appendChild(form);
            form.submit();
        } catch (error) {
            console.error("Payment retry error:", error);
            toast.error(error.response?.data?.detail || "Payment retry failed. Please try again from Cart.");
            setRetrying(false);
        }
    };

    return (
        <div className="min-h-screen pt-20 sm:pt-24 pb-12 sm:pb-16 px-3 sm:px-6 bg-[#0F172A] flex items-center justify-center">
            {isSuccess && order && <GoogleCustomerReviewsOptIn order={order} />}
            <div className="max-w-3xl w-full space-y-6">
                
                {/* Header Card */}
                <motion.div 
                    initial={{ opacity: 0, y: -20 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="bg-tronix-card border border-white/10 rounded-2xl p-5 sm:p-8 text-center relative overflow-hidden shadow-2xl"
                >
                    <div className="absolute top-0 right-0 w-64 h-64 bg-tronix-primary/5 rounded-full blur-[80px] -mr-32 -mt-32 pointer-events-none" />
                    
                    <div className="flex justify-center mb-5 sm:mb-6">
                        {isSuccess ? (
                            <motion.div
                                initial={{ scale: 0 }}
                                animate={{ scale: 1, rotate: 360 }}
                                transition={{ type: 'spring', stiffness: 200, damping: 15 }}
                            >
                                <CheckCircle className="text-emerald-500 w-20 h-20 sm:w-24 sm:h-24 drop-shadow-[0_0_15px_rgba(16,185,129,0.3)]" />
                            </motion.div>
                        ) : isBounced ? (
                            <motion.div
                                initial={{ scale: 0 }}
                                animate={{ scale: 1 }}
                                transition={{ type: 'spring', stiffness: 200, damping: 15 }}
                            >
                                <AlertTriangle className="text-amber-400 w-20 h-20 sm:w-24 sm:h-24 drop-shadow-[0_0_15px_rgba(251,191,36,0.35)]" />
                            </motion.div>
                        ) : isCancelled ? (
                            <motion.div
                                initial={{ scale: 0 }}
                                animate={{ scale: 1 }}
                                transition={{ type: 'spring', stiffness: 200, damping: 15 }}
                            >
                                <Ban className="text-rose-400 w-20 h-20 sm:w-24 sm:h-24 drop-shadow-[0_0_15px_rgba(251,113,133,0.35)]" />
                            </motion.div>
                        ) : (
                            <motion.div
                                initial={{ scale: 0 }}
                                animate={{ scale: 1 }}
                                transition={{ type: 'spring', stiffness: 200, damping: 15 }}
                            >
                                <XCircle className="text-red-500 w-20 h-20 sm:w-24 sm:h-24 drop-shadow-[0_0_15px_rgba(239,68,68,0.3)]" />
                            </motion.div>
                        )}
                    </div>

                    <h1 className="text-2xl sm:text-3xl md:text-4xl font-display font-bold text-white mb-3">
                        {isSuccess 
                            ? 'Payment Successful!' 
                            : isBounced 
                            ? 'Payment Bounced / Bank Declined' 
                            : isCancelled 
                            ? 'Payment Cancelled' 
                            : 'Payment Failed'}
                    </h1>

                    <p className="text-gray-400 max-w-md mx-auto mb-6 text-sm sm:text-base leading-relaxed">
                        {isSuccess
                            ? "Thank you! Your transaction completed successfully. Your order is placed and pending fulfillment."
                            : isBounced
                            ? (reasonParam || order?.cancellation_reason || "Your bank or card issuer declined the transaction (e.g. card limit, insufficient funds, or authentication bounce). Your order is saved and you can retry below.")
                            : isCancelled
                            ? "Checkout was cancelled before the transaction was completed. Your cart and order details are safe, and you can retry anytime below."
                            : "We couldn't process your payment. Your cart remains intact, and you can try again below."}
                    </p>

                    {txnid && (
                        <div className="inline-flex max-w-full flex-wrap items-center justify-center gap-1.5 sm:gap-2 bg-white/5 border border-white/5 px-3 sm:px-4 py-1.5 rounded-full text-xs text-gray-300">
                            <span className="font-semibold text-gray-500 uppercase">Transaction ID:</span>
                            <span className="font-mono text-tronix-accent break-all">{txnid}</span>
                        </div>
                    )}
                </motion.div>

                {/* Loading / Order Details Card */}
                {txnid && (
                    <motion.div
                        initial={{ opacity: 0, y: 20 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: 0.1 }}
                        className="bg-tronix-card border border-white/10 rounded-2xl overflow-hidden shadow-2xl"
                    >
                        {loadingOrder ? (
                            <div className="p-8 sm:p-12 text-center text-gray-400 flex flex-col items-center justify-center gap-3">
                                <Loader size={32} className="animate-spin text-tronix-primary" />
                                <p className="text-sm sm:text-base">Loading purchase details...</p>
                            </div>
                        ) : order ? (
                            <div>
                                {/* Summary Header */}
                                <div className="p-4 sm:p-6 border-b border-white/10 bg-white/[0.02] flex flex-wrap justify-between items-center gap-3 sm:gap-4">
                                    <div className="flex items-center gap-3">
                                        <Package className="text-tronix-primary" size={22} />
                                        <div>
                                            <p className="text-xs text-gray-400 font-bold uppercase tracking-wider">Order Reference</p>
                                            <p className="text-white font-bold">#order_tronix_{String(order.id).padStart(4, '0')}</p>
                                        </div>
                                    </div>
                                    <div className="flex items-center gap-3">
                                        <Calendar className="text-gray-400" size={20} />
                                        <div>
                                            <p className="text-xs text-gray-400 font-bold uppercase tracking-wider">Order Placed At</p>
                                            <p className="text-white font-medium text-sm">
                                                {formatOrderDateTime(order.created_at)}
                                            </p>
                                        </div>
                                    </div>
                                    <div className="flex items-center">
                                        {order.status === 'payment_bounced' ? (
                                            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider bg-amber-500/15 text-amber-300 border border-amber-500/30 flex items-center gap-1.5 shadow-sm">
                                                <AlertTriangle size={13} className="text-amber-400" /> Payment Bounced
                                            </span>
                                        ) : order.status === 'payment_cancelled' ? (
                                            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider bg-rose-500/15 text-rose-300 border border-rose-500/30 flex items-center gap-1.5 shadow-sm">
                                                <Ban size={13} className="text-rose-400" /> Payment Cancelled
                                            </span>
                                        ) : order.status === 'payment_failed' ? (
                                            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider bg-red-500/15 text-red-300 border border-red-500/30 flex items-center gap-1.5 shadow-sm">
                                                <XCircle size={13} className="text-red-400" /> Payment Failed
                                            </span>
                                        ) : order.status === 'payment_received' || order.status === 'confirmed' ? (
                                            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 flex items-center gap-1.5 shadow-sm">
                                                <CheckCircle size={13} className="text-emerald-400" /> Payment Confirmed
                                            </span>
                                        ) : (
                                            <span className="px-3.5 py-1.5 rounded-full text-xs font-bold uppercase tracking-wider bg-yellow-500/15 text-yellow-300 border border-yellow-500/30 flex items-center gap-1.5">
                                                ⏳ Awaiting Payment
                                            </span>
                                        )}
                                    </div>
                                </div>

                                {/* Items list */}
                                <div className="p-4 sm:p-6 border-b border-white/10 space-y-4">
                                    <h3 className="text-sm font-bold text-gray-400 uppercase tracking-wider mb-2">Items Purchased</h3>
                                    {order.items && order.items.map((item) => (
                                        <div key={item.id} className="flex gap-3 sm:gap-4 items-center justify-between">
                                            <div className="flex gap-2.5 sm:gap-3 items-center min-w-0 flex-1">
                                                <div className="w-11 h-11 sm:w-12 sm:h-12 bg-white/5 rounded-lg flex-shrink-0 flex items-center justify-center p-1 border border-white/5">
                                                    <img src={getImageUrl(item.product?.image)} className="max-w-full max-h-full object-contain" alt="Product" />
                                                </div>
                                                <div className="min-w-0 flex-1">
                                                    <p className="text-xs sm:text-sm font-semibold text-white truncate">{item.product?.title || 'Product Item'}</p>
                                                    <p className="text-[11px] sm:text-xs text-gray-500">Qty: {item.quantity}</p>
                                                </div>
                                            </div>
                                            <p className="text-xs sm:text-sm font-bold text-white shrink-0">₹{item.price_at_purchase * item.quantity}</p>
                                        </div>
                                    ))}
                                </div>

                                {/* Address & Bill Details */}
                                <div className="grid grid-cols-1 md:grid-cols-2">
                                    {/* Shipping Address */}
                                    <div className="p-4 sm:p-6 border-b md:border-b-0 md:border-r border-white/10 space-y-2">
                                        <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider flex items-center gap-1.5 mb-3">
                                            <MapPin size={14} className="text-tronix-primary" /> {order.shipping_method === 'pickup' ? 'Store Pickup Location' : 'Shipping Address'}
                                        </h4>
                                        {order.shipping_method === 'pickup' ? (
                                            <>
                                                <p className="text-sm font-bold text-white">Tronix365 Pune Office Desk</p>
                                                <p className="text-xs sm:text-sm text-gray-300">Pickup Counter | Operating Hours: 9:30 AM – 6:00 PM</p>
                                                <p className="text-xs sm:text-sm text-gray-400">Customer: {order.full_name} (Mobile: {order.phone})</p>
                                            </>
                                        ) : (
                                            <>
                                                <p className="text-sm font-bold text-white">{order.full_name}</p>
                                                <p className="text-xs sm:text-sm text-gray-400 leading-relaxed">{order.address_line}</p>
                                                <p className="text-xs sm:text-sm text-gray-400 leading-relaxed">{order.city}, {order.state} - {order.pincode}</p>
                                                <p className="text-xs sm:text-sm text-gray-400">Mobile: {order.phone}</p>
                                            </>
                                        )}
                                    </div>

                                    {/* Bill Breakdown */}
                                    <div className="p-4 sm:p-6 space-y-3 bg-white/[0.01]">
                                        <h4 className="text-xs font-bold text-gray-400 uppercase tracking-wider flex items-center gap-1.5 mb-3">
                                            <CreditCard size={14} className="text-tronix-accent" /> Payment Summary
                                        </h4>
                                        <div className="flex justify-between text-xs text-gray-400">
                                            <span>Subtotal (excl. GST):</span>
                                            <span>₹{(order.subtotal_before_gst ?? (order.total_amount - (order.gst_amount || 0))).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
                                        </div>
                                        <div className="flex justify-between text-xs text-yellow-400">
                                            <span>CGST (9%):</span>
                                            <span>+ ₹{((order.gst_amount || 0) / 2).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
                                        </div>
                                        <div className="flex justify-between text-xs text-yellow-400">
                                            <span>SGST (9%):</span>
                                            <span>+ ₹{((order.gst_amount || 0) / 2).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
                                        </div>
                                        <div className="flex justify-between text-xs text-gray-400">
                                            <span>Shipping ({order.shipping_method === 'pickup' ? 'Store Pickup (Pune Office)' : order.shipping_method ? order.shipping_method.charAt(0).toUpperCase() + order.shipping_method.slice(1) : 'Standard'}):</span>
                                            <span className={order.shipping_cost > 0 ? 'text-white' : 'text-emerald-400'}>
                                                {order.shipping_cost > 0 ? `₹${Number(order.shipping_cost).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : 'FREE'}
                                            </span>
                                        </div>
                                        {order.coupon_code && (
                                            <div className="flex justify-between text-xs text-emerald-400">
                                                <span>Coupon Discount ({order.coupon_code}):</span>
                                                <span>- ₹{Number(order.discount_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
                                            </div>
                                        )}
                                        <div className="flex justify-between text-sm font-bold text-white pt-2 border-t border-white/10">
                                            <span>Paid Amount:</span>
                                            <span className="text-tronix-accent">₹{Number(order.total_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        ) : (
                            <div className="p-6 text-center text-red-400 flex items-center gap-2 justify-center">
                                <AlertCircle size={20} />
                                <p>Failed to retrieve summary for this order record.</p>
                            </div>
                        )}
                    </motion.div>
                )}

                {/* Actions Row */}
                <motion.div 
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.2 }}
                    className="flex flex-col sm:flex-row gap-4"
                >
                    {isSuccess ? (
                        <>
                            <button
                                onClick={() => navigate('/dashboard')}
                                className="flex-1 bg-tronix-primary hover:bg-violet-600 text-white font-bold py-3.5 rounded-xl shadow-lg shadow-tronix-primary/20 transition-all flex items-center justify-center gap-2"
                            >
                                <ShoppingBag size={18} />
                                Track Order Details
                            </button>
                            <Link
                                to="/shop"
                                className="flex-1 bg-white/5 hover:bg-white/10 text-white font-bold py-3.5 rounded-xl border border-white/10 transition-all text-center flex items-center justify-center gap-2"
                            >
                                <ArrowLeft size={18} />
                                Continue Shopping
                            </Link>
                        </>
                    ) : (
                        <>
                            {order && (
                                <button
                                    onClick={handleRetryPayment}
                                    disabled={retrying}
                                    className="flex-grow bg-emerald-500 hover:bg-emerald-600 text-white font-bold py-3.5 rounded-xl shadow-lg shadow-emerald-500/20 transition-all flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                >
                                    {retrying ? (
                                        <>
                                            <Loader size={18} className="animate-spin" />
                                            Redirecting to Gateway...
                                        </>
                                    ) : (
                                        <>
                                            <RefreshCw size={18} />
                                            Retry Secure Payment
                                        </>
                                    )}
                                </button>
                            )}
                            <Link
                                to="/cart"
                                className="flex-1 bg-white/5 hover:bg-white/10 text-white font-bold py-3.5 rounded-xl border border-white/10 transition-all text-center flex items-center justify-center gap-2"
                            >
                                <ShoppingBag size={18} />
                                Back to Shopping Cart
                            </Link>
                        </>
                    )}
                </motion.div>
            </div>
        </div>
    );
};

export default PaymentStatus;
