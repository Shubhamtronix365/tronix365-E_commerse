import React, { useState } from 'react';
import toast from 'react-hot-toast';
import { ShoppingCart, Eye, Heart, Share2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { useWishlist } from '../../context/WishlistContext';
import { useCart } from '../../context/CartContext';
import { useCartAnimation } from '../../context/CartAnimationContext';
import { getImageUrl } from '../../utils/imageUtils';
import { slugify } from '../../utils/slugify';
import { formatPrice } from '../../utils/priceUtils';
import Image from '../common/Image';
import ShareModal from '../common/ShareModal';

const ProductCard = ({ product }) => {
    const { toggleWishlist, isInWishlist } = useWishlist();
    const { addToCart } = useCart();
    const { animateToCart } = useCartAnimation();
    const [isShareOpen, setIsShareOpen] = useState(false);
    const isWishlisted = isInWishlist(product.id);

    const handleAddToCart = async (e) => {
        e.preventDefault();
        const buttonRect = e.currentTarget.getBoundingClientRect();
        const success = await addToCart(product);
        if (success) {
            animateToCart(buttonRect);
            toast.success(`Added ${product.title} to cart`);
        }
    };

    const handleOpenShare = (e) => {
        e.preventDefault();
        e.stopPropagation();
        setIsShareOpen(true);
    };

    return (
        <>
            <motion.div
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                className="group relative bg-[#0a0d24]/75 border border-slate-800/80 rounded-2xl overflow-hidden hover:border-purple-500/50 hover:shadow-xl hover:shadow-purple-500/10 backdrop-blur-md transition-all duration-300 h-full flex flex-col justify-between"
            >
                {/* Image & Quick Action Overlay Container */}
                <div className="relative h-36 xs:h-40 sm:h-48 overflow-hidden bg-gradient-to-b from-purple-950/20 via-slate-950/70 to-slate-950/90 p-2.5 sm:p-3 flex items-center justify-center border-b border-white/5">
                    {/* Top Floating Glassmorphic Action Bar (Share & Wishlist) */}
                    <div className="absolute top-2.5 right-2.5 z-20 flex items-center gap-1 bg-black/50 backdrop-blur-md p-1 rounded-full border border-white/10 shadow-lg">
                        <button
                            onClick={handleOpenShare}
                            className="p-1.5 rounded-full text-gray-300 hover:text-violet-300 hover:bg-white/15 transition-all cursor-pointer"
                            title="Share Product Link"
                        >
                            <Share2 size={14} />
                        </button>
                        <button
                            onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                toggleWishlist(product);
                                if (isWishlisted) {
                                    toast.error('Removed from Wishlist');
                                } else {
                                    toast.success('Added to Wishlist');
                                }
                            }}
                            className={`p-1.5 rounded-full transition-all cursor-pointer ${
                                isWishlisted 
                                    ? 'text-red-500 bg-red-500/20' 
                                    : 'text-gray-300 hover:text-white hover:bg-white/15'
                            }`}
                            title={isWishlisted ? 'Remove from Wishlist' : 'Add to Wishlist'}
                        >
                            <Heart size={14} fill={isWishlisted ? "currentColor" : "none"} />
                        </button>
                    </div>

                    {/* Main Image Link */}
                    <Link 
                        to={`/product/${slugify(product.title)}`} 
                        className="w-full h-full bg-white/95 rounded-xl p-2.5 flex items-center justify-center shadow-inner group-hover:scale-105 transition-transform duration-500 overflow-hidden"
                    >
                        <Image
                            src={getImageUrl(product.image)}
                            alt={product.title}
                            title={product.title}
                            width={300}
                            height={300}
                            className="max-h-full max-w-full object-contain mix-blend-multiply"
                        />
                    </Link>

                    {/* Out of Stock Overlay */}
                    {product.stock === 0 && (
                        <div className="absolute inset-0 bg-black/75 flex items-center justify-center z-10 backdrop-blur-[2px]">
                            <span className="bg-red-500 text-white text-[10px] sm:text-xs font-bold px-3 py-1 rounded-full uppercase tracking-wider shadow-lg">
                                Out of Stock
                            </span>
                        </div>
                    )}

                    {/* Desktop Hover Quick View Indicator */}
                    <div className={`absolute inset-0 bg-black/35 opacity-0 lg:group-hover:opacity-100 transition-opacity duration-300 flex items-center justify-center gap-2 backdrop-blur-[2px] pointer-events-none ${product.stock === 0 ? 'hidden' : ''}`}>
                        <div className="p-3 bg-tronix-primary text-white rounded-full shadow-lg shadow-tronix-primary/40 transform scale-90 lg:group-hover:scale-100 transition-transform duration-300">
                            <Eye size={20} />
                        </div>
                    </div>
                </div>

                {/* Content Details */}
                <div className="p-3 sm:p-4 flex-1 flex flex-col justify-between space-y-2 sm:space-y-3">
                    <div>
                        <div className="flex items-center justify-between text-[11px] sm:text-xs text-purple-400 font-medium mb-1">
                            <span className="truncate">{product.category || 'Development Boards'}</span>
                            {(product.sku || product.skv) && (
                                <span className="font-mono text-[10px] text-gray-400 bg-white/5 px-1.5 py-0.5 rounded border border-white/5 shrink-0 ml-1">
                                    {product.sku || product.skv}
                                </span>
                            )}
                        </div>
                        <Link to={`/product/${slugify(product.title)}`} className="block">
                            <h3 className="text-white font-medium text-xs sm:text-sm md:text-base leading-snug line-clamp-2 group-hover:text-purple-300 transition-colors min-h-[2.5rem]">
                                {product.title}
                            </h3>
                        </Link>
                        
                        {/* Price Section */}
                        <div className="flex items-center flex-wrap gap-2 mt-2">
                            {product.mrp && Number(product.mrp) > Number(product.price) ? (
                                <>
                                    <span className="text-sm sm:text-base font-bold text-cyan-400">₹{formatPrice(product.price)}</span>
                                    <span className="text-xs text-tronix-muted line-through">₹{formatPrice(product.mrp)}</span>
                                    <span className="text-[10px] font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
                                        {Math.round(((Number(product.mrp) - Number(product.price)) / Number(product.mrp)) * 100)}% OFF
                                    </span>
                                </>
                            ) : (
                                <span className="text-sm sm:text-base font-bold text-cyan-400">₹{formatPrice(product.price)}</span>
                            )}
                        </div>
                    </div>

                    {/* Full Width Responsive Add to Cart Button */}
                    <div>
                        <button
                            onClick={handleAddToCart}
                            disabled={product.stock === 0}
                            className="w-full bg-slate-900/60 hover:bg-purple-600 text-white text-[11px] sm:text-sm font-semibold py-2 sm:py-2.5 px-2.5 sm:px-3 rounded-xl border border-slate-700/80 hover:border-purple-500 transition-all flex items-center justify-center gap-1.5 sm:gap-2 disabled:opacity-50 disabled:hover:bg-slate-900/60 cursor-pointer shadow-md"
                        >
                            <ShoppingCart size={15} />
                            <span>{product.stock === 0 ? 'Out of Stock' : 'Add to Cart'}</span>
                        </button>
                    </div>
                </div>
            </motion.div>

            {/* Share Modal Popup */}
            <ShareModal
                isOpen={isShareOpen}
                onClose={() => setIsShareOpen(false)}
                product={product}
            />
        </>
    );
};

export default ProductCard;
