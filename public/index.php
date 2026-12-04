<?php
// PHP Meta-tag Injector for React SPA (Hostinger/Apache)
// Intercepts search engines and injects SEO meta tags & structured data.

$baseUrl = "https://www.tronix365.in/e-commerse";

// Shared helper to load environment variables from server env or local .env files
function getEnvConfigValue($keys, $default = null) {
    foreach ((array)$keys as $key) {
        $val = getenv($key);
        if ($val !== false && trim($val) !== '') {
            return trim($val);
        }
    }

    $paths = [
        __DIR__ . '/.env',
        __DIR__ . '/.env.production',
        __DIR__ . '/../.env',
        __DIR__ . '/../.env.production',
        __DIR__ . '/../backend/.env',
        __DIR__ . '/backend/.env',
    ];

    foreach ($paths as $path) {
        if (file_exists($path)) {
            $lines = file($path, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
            foreach ($lines as $line) {
                if (strpos(trim($line), '#') === 0) continue;
                $parts = explode('=', $line, 2);
                if (count($parts) === 2 && in_array(trim($parts[0]), (array)$keys, true)) {
                    $val = trim($parts[1], " \t\n\r\0\x0B\"'");
                    if ($val !== '') {
                        return $val;
                    }
                }
            }
        }
    }
    return $default;
}

function getApiUrl() {
    return getEnvConfigValue(['VITE_API_URL', 'API_URL'], "https://tronix365-e-commerse-lk8l.onrender.com");
}

$apiUrl = getApiUrl();

function getDatabaseUrl() {
    return getEnvConfigValue(['DATABASE_URL'], null);
}

function getMerchantStoreCode() {
    $fromQuery = isset($_GET['store_code']) ? trim((string)$_GET['store_code']) : '';
    if ($fromQuery !== '') {
        return $fromQuery;
    }
    return getEnvConfigValue(['GOOGLE_MERCHANT_STORE_CODE'], '');
}

// Normalize function matching frontend src/utils/slugify.js (dots become dashes)
function phpNormalize($s) {
    if (!$s) return "";
    $t = html_entity_decode((string)$s, ENT_QUOTES | ENT_HTML5, 'UTF-8');
    $t = strtolower(trim($t));
    $t = str_ireplace(['&amp;', '&'], '', $t);
    $t = str_replace(['.', '_'], '-', $t);
    $t = preg_replace('/\s+/', '-', $t);
    $t = preg_replace('/[^\w\-]+/', '', $t);
    $t = preg_replace('/--+/', '-', $t);
    return trim($t, '-');
}

// Legacy normalizer (dots stripped) so old URLs can still resolve and 301-redirect
function phpNormalizeLegacy($s) {
    if (!$s) return "";
    $t = strtolower((string)$s);
    $t = preg_replace('/[^a-z0-9\s_-]/', '', $t);
    $t = preg_replace('/[\s_-]+/', '-', $t);
    return trim($t, '-');
}

// Robust URL fetching using cURL (fallback to file_get_contents)
function fetchUrl($url, $timeout = 5.0, $accept = 'application/json') {
    if (function_exists('curl_init')) {
        $ch = curl_init();
        curl_setopt($ch, CURLOPT_URL, $url);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_TIMEOUT, $timeout);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
        curl_setopt($ch, CURLOPT_HTTPHEADER, [
            "Accept: $accept"
        ]);
        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        if ($httpCode === 200) {
            return $response;
        }
        return false;
    } else {
        $ctx = stream_context_create([
            'http' => [
                'timeout' => $timeout,
                'header' => "Accept: $accept\r\n"
            ]
        ]);
        return @file_get_contents($url, false, $ctx);
    }
}

// Initialize direct PostgreSQL connection using PDO (highly available, bypasses Render cold starts)
$pdo = null;
$dbUrl = getDatabaseUrl();
if ($dbUrl && extension_loaded('pdo') && in_array('pgsql', PDO::getAvailableDrivers())) {
    $parsedUrl = parse_url($dbUrl);
    if ($parsedUrl) {
        $host = $parsedUrl['host'] ?? 'localhost';
        $port = $parsedUrl['port'] ?? 5432;
        $dbname = ltrim($parsedUrl['path'] ?? '', '/');
        $user = $parsedUrl['user'] ?? '';
        $pass = $parsedUrl['pass'] ?? '';
        
        $sslmode = "require";
        if (isset($parsedUrl['query'])) {
            parse_str($parsedUrl['query'], $queryParams);
            if (isset($queryParams['sslmode'])) {
                $sslmode = $queryParams['sslmode'];
            }
        }
        
        $dsn = "pgsql:host=$host;port=$port;dbname=$dbname;sslmode=$sslmode";
        try {
            $pdo = new PDO($dsn, $user, $pass, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_TIMEOUT => 3
            ]);
        } catch (Throwable $e) {
            $pdo = null;
            error_log("Database connection failed: " . $e->getMessage());
        }
    }
}

// 1. Determine request path
$requestUri = $_SERVER['REQUEST_URI'];
$parsedRequestUrl = parse_url($requestUri);
$cleanPath = $parsedRequestUrl['path'];

// Remove subdirectory path /e-commerse/ from request robustly (only from the start of path)
$path = $cleanPath;
if (strpos($path, '/e-commerse') === 0) {
    $path = substr($path, strlen('/e-commerse'));
}
$path = trim($path, '/');

function xmlEscapeStr($str) {
    return htmlspecialchars((string)$str, ENT_XML1 | ENT_QUOTES, 'UTF-8');
}

function isPlaceholderImg($img) {
    if (empty($img) || !is_string($img)) return true;
    $lower = strtolower(trim($img));
    if ($lower === '') return true;
    return strpos($lower, 'placehold.co') !== false
        || strpos($lower, 'no+image') !== false
        || strpos($lower, 'no image') !== false
        || strpos($lower, 'data:') === 0
        || strpos($lower, 'localhost') !== false
        || strpos($lower, '127.0.0.1') !== false;
}

function resolveFeedImageUrl($rawImg, $apiUrl) {
    if (isPlaceholderImg($rawImg)) return null;
    $clean = str_replace(' ', '%20', trim($rawImg));
    if (strpos($clean, 'http://') === 0 || strpos($clean, 'https://') === 0) {
        return $clean;
    }
    return rtrim($apiUrl, '/') . '/' . ltrim($clean, '/');
}

function loadCatalogProducts($pdo, $apiUrl) {
    $products = null;
    if ($pdo) {
        try {
            $stmt = $pdo->query("SELECT id, title, description, category, skv, sku, image, images, price, stock, is_price_pending, tower_order_only FROM products ORDER BY id ASC");
            $products = $stmt->fetchAll();
        } catch (Throwable $e) {
            $products = null;
        }
    }
    if (!$products) {
        $response = fetchUrl("$apiUrl/products?limit=1000", 5.0);
        if ($response) {
            $products = json_decode($response, true);
        }
    }
    if (!$products) {
        $jsonPath = __DIR__ . '/products_metadata.json';
        if (file_exists($jsonPath)) {
            $products = json_decode(file_get_contents($jsonPath), true);
        }
    }
    return is_array($products) ? $products : [];
}

function loadCatalogCategories($pdo, $apiUrl) {
    $cats = [];
    if ($pdo) {
        try {
            $stmt = $pdo->query("SELECT name FROM categories WHERE is_active = TRUE ORDER BY sort_order ASC, name ASC");
            $rows = $stmt->fetchAll();
            foreach ($rows as $r) {
                $slug = phpNormalize($r['name'] ?? '');
                if ($slug !== '') {
                    $cats[] = "/category/$slug";
                }
            }
        } catch (Throwable $e) {
            $cats = [];
        }
    }
    if (empty($cats)) {
        $response = fetchUrl("$apiUrl/categories", 4.0);
        if ($response) {
            $decoded = json_decode($response, true);
            if (is_array($decoded)) {
                foreach ($decoded as $c) {
                    $name = is_string($c) ? $c : ($c['name'] ?? ($c['category'] ?? ''));
                    $slug = phpNormalize($name);
                    if ($slug !== '') {
                        $cats[] = "/category/$slug";
                    }
                }
            }
        }
    }
    if (empty($cats)) {
        return [
            '/category/development-boards',
            '/category/sensors',
            '/category/modules',
            '/category/motors',
            '/category/battery',
            '/category/displays',
            '/category/relays',
            '/category/led',
            '/category/wheels',
            '/category/socket',
            '/category/connector',
            '/category/keypad',
            '/category/switches',
            '/category/cables',
            '/category/miscellaneous',
            '/category/other',
        ];
    }
    return array_values(array_unique($cats));
}

// DYNAMIC SITEMAP INTERCEPTION (Queries Neon DB directly to avoid Render timeouts)
if ($path === 'sitemap.xml') {
    header("Content-Type: application/xml; charset=utf-8");
    $products = loadCatalogProducts($pdo, $apiUrl);
    
    $staticRoutes = ['', '/shop', '/categories', '/blogs', '/tower-orders', '/about', '/contact', '/terms', '/privacy', '/return-refund'];
    $categoryRoutes = loadCatalogCategories($pdo, $apiUrl);
    
    $xml = '<?xml version="1.0" encoding="UTF-8"?>' . "\n";
    $xml .= '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' . "\n";
    
    foreach ($staticRoutes as $r) {
        $priority = ($r === '') ? '1.0' : (($r === '/shop' || $r === '/categories' || $r === '/blogs') ? '0.8' : '0.5');
        $loc = ($r === '') ? "$baseUrl/" : "$baseUrl$r";
        $xml .= "  <url>\n    <loc>$loc</loc>\n    <changefreq>daily</changefreq>\n    <priority>$priority</priority>\n  </url>\n";
    }
    
    foreach ($categoryRoutes as $r) {
        $xml .= "  <url>\n    <loc>$baseUrl$r</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>\n  </url>\n";
    }
    
    foreach ($products as $p) {
        $slug = phpNormalize($p['title'] ?? '');
        if (!empty($slug)) {
            $xml .= "  <url>\n    <loc>$baseUrl/product/$slug</loc>\n    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>\n";
        }
    }
    
    $xml .= '</urlset>';
    echo $xml;
    exit;
}

function buildNormalizedMerchantItems($products, $baseUrl, $apiUrl) {
    $seenIds = [];
    $items = [];

    foreach ($products as $p) {
        $pTitle = trim($p['title'] ?? '');
        $price = isset($p['price']) ? (float)$p['price'] : 0.0;
        $isPending = !empty($p['is_price_pending']);
        if ($pTitle === '' || $isPending || $price <= 0) {
            continue;
        }

        $slug = phpNormalize($pTitle);
        if ($slug === '') {
            continue;
        }

        $imgUrls = [];
        $primaryImg = resolveFeedImageUrl($p['image'] ?? '', $apiUrl);
        if ($primaryImg) {
            $imgUrls[] = $primaryImg;
        }
        $gallery = $p['images'] ?? null;
        if (is_string($gallery)) {
            $gallery = json_decode($gallery, true);
        }
        if (is_array($gallery)) {
            foreach ($gallery as $gImg) {
                $resolved = resolveFeedImageUrl($gImg, $apiUrl);
                if ($resolved && !in_array($resolved, $imgUrls, true)) {
                    $imgUrls[] = $resolved;
                }
            }
        }
        if (empty($imgUrls)) {
            continue;
        }

        $cat = trim($p['category'] ?? 'Electronics') ?: 'Electronics';
        $catCode = substr(preg_replace('/[^A-Za-z]/', '', $cat), 0, 3);
        $catCode = strtoupper($catCode ?: 'MSC');
        $prodId = $p['id'] ?? '';
        $rawSku = trim($p['skv'] ?? ($p['sku'] ?? ''));
        $itemId = $rawSku !== '' ? $rawSku : "TRX-{$catCode}-{$prodId}";
        if (isset($seenIds[$itemId])) {
            $itemId = "{$itemId}-{$prodId}";
        }
        $seenIds[$itemId] = true;

        $rawDesc = trim(strip_tags((string)($p['description'] ?? '')));
        if (strlen($rawDesc) < 30) {
            $rawDesc = "Buy genuine $pTitle online at Tronix365 India. High-quality " . strtolower($cat) . " component for prototyping, IoT, robotics, and embedded electronics projects with fast pan-India shipping.";
        }
        $cleanTitle = preg_replace('/\s+/', ' ', html_entity_decode(strip_tags($pTitle), ENT_QUOTES | ENT_HTML5, 'UTF-8'));
        if (strlen($cleanTitle) > 150) {
            $cleanTitle = rtrim(substr($cleanTitle, 0, 147)) . '...';
        }
        $cleanDesc = preg_replace('/\s+/', ' ', html_entity_decode($rawDesc, ENT_QUOTES | ENT_HTML5, 'UTF-8'));
        if (strlen($cleanDesc) > 5000) {
            $cleanDesc = rtrim(substr($cleanDesc, 0, 4997)) . '...';
        }

        $stock = isset($p['stock']) ? max(0, (int)$p['stock']) : 0;
        $towerOnly = !empty($p['tower_order_only']);
        $effectiveStock = $towerOnly ? 0 : $stock;

        $items[] = [
            'id' => $itemId,
            'title' => $cleanTitle,
            'description' => $cleanDesc,
            'link' => "$baseUrl/product/$slug",
            'images' => $imgUrls,
            'availability' => $effectiveStock > 0 ? 'in_stock' : 'out_of_stock',
            'quantity' => $effectiveStock,
            'price' => number_format($price, 2, '.', '') . ' INR',
            'category' => $cat,
        ];
    }

    return $items;
}

// GOOGLE MERCHANT CENTER PRODUCT FEED (RSS 2.0 XML)
if ($path === 'google-merchant-feed.xml') {
    header("Content-Type: application/xml; charset=utf-8");
    header("Cache-Control: public, max-age=1800");

    // If direct DB is unavailable, proxy the live FastAPI feed endpoint first
    if (!$pdo) {
        $backendFeed = fetchUrl("$apiUrl/feed/google-merchant.xml", 8.0, 'application/xml');
        if ($backendFeed && strpos($backendFeed, '<rss') !== false) {
            echo $backendFeed;
            exit;
        }
    }

    $products = loadCatalogProducts($pdo, $apiUrl);
    $itemsXml = "";

    foreach (buildNormalizedMerchantItems($products, $baseUrl, $apiUrl) as $item) {
        $additionalImgs = '';
        foreach (array_slice($item['images'], 1, 10) as $extraImg) {
            $additionalImgs .= "\n      <g:additional_image_link>" . xmlEscapeStr($extraImg) . "</g:additional_image_link>";
        }

        $itemsXml .= "    <item>\n"
            . "      <g:id>" . xmlEscapeStr($item['id']) . "</g:id>\n"
            . "      <g:title>" . xmlEscapeStr($item['title']) . "</g:title>\n"
            . "      <g:description>" . xmlEscapeStr($item['description']) . "</g:description>\n"
            . "      <g:link>" . xmlEscapeStr($item['link']) . "</g:link>\n"
            . "      <g:image_link>" . xmlEscapeStr($item['images'][0]) . "</g:image_link>"
            . $additionalImgs . "\n"
            . "      <g:availability>{$item['availability']}</g:availability>\n"
            . "      <g:price>{$item['price']}</g:price>\n"
            . "      <g:condition>new</g:condition>\n"
            . "      <g:brand>Tronix365</g:brand>\n"
            . "      <g:mpn>" . xmlEscapeStr($item['id']) . "</g:mpn>\n"
            . "      <g:identifier_exists>no</g:identifier_exists>\n"
            . "      <g:product_type>" . xmlEscapeStr($item['category']) . "</g:product_type>\n"
            . "      <g:shipping>\n"
            . "        <g:country>IN</g:country>\n"
            . "        <g:service>Standard</g:service>\n"
            . "        <g:price>69.00 INR</g:price>\n"
            . "      </g:shipping>\n"
            . "    </item>\n";
    }

    echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n"
        . '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">' . "\n"
        . "  <channel>\n"
        . "    <title>Tronix365 Product Feed</title>\n"
        . "    <link>" . xmlEscapeStr("$baseUrl/") . "</link>\n"
        . "    <description>Electronic components, microcontrollers, sensors, and IoT modules from Tronix365 India.</description>\n"
        . $itemsXml
        . "  </channel>\n"
        . "</rss>\n";
    exit;
}

// GOOGLE MERCHANT CENTER LOCAL PRODUCT INVENTORY FEED (RSS 2.0 XML)
if ($path === 'google-local-inventory-feed.xml') {
    $storeCode = getMerchantStoreCode();
    if ($storeCode === '') {
        http_response_code(400);
        header("Content-Type: application/json; charset=utf-8");
        echo json_encode([
            "error" => "Missing Google Business Profile store_code. Pass ?store_code=YOUR_CODE or set GOOGLE_MERCHANT_STORE_CODE in .env."
        ]);
        exit;
    }

    header("Content-Type: application/xml; charset=utf-8");
    header("Cache-Control: public, max-age=1800");

    if (!$pdo) {
        $backendFeed = fetchUrl("$apiUrl/feed/google-local-inventory.xml?store_code=" . rawurlencode($storeCode), 8.0, 'application/xml');
        if ($backendFeed && strpos($backendFeed, '<rss') !== false) {
            echo $backendFeed;
            exit;
        }
    }

    $products = loadCatalogProducts($pdo, $apiUrl);
    $itemsXml = "";
    foreach (buildNormalizedMerchantItems($products, $baseUrl, $apiUrl) as $item) {
        $itemsXml .= "    <item>\n"
            . "      <g:store_code>" . xmlEscapeStr($storeCode) . "</g:store_code>\n"
            . "      <g:id>" . xmlEscapeStr($item['id']) . "</g:id>\n"
            . "      <g:availability>{$item['availability']}</g:availability>\n"
            . "      <g:quantity>{$item['quantity']}</g:quantity>\n"
            . "      <g:price>{$item['price']}</g:price>\n"
            . "    </item>\n";
    }

    echo '<?xml version="1.0" encoding="UTF-8"?>' . "\n"
        . '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">' . "\n"
        . "  <channel>\n"
        . "    <title>Tronix365 Local Store Inventory Feed</title>\n"
        . "    <link>" . xmlEscapeStr("$baseUrl/") . "</link>\n"
        . "    <description>In-store inventory feed for Tronix365 physical shop.</description>\n"
        . $itemsXml
        . "  </channel>\n"
        . "</rss>\n";
    exit;
}

// Defaults
$title = "Tronix365 | Premium Electronic Components";
$description = "Shop high-quality Arduino boards, sensors, ESP32 modules, robotics parts, and IoT devices at Tronix365.";
$image = $baseUrl . "/Tronix3650final_circular.png";
$ogType = "website";
$robotsDirective = "index, follow";
$includeCanonical = true;

// Canonical URL cleanup: remove query parameters and trailing slashes consistently
$url = "https://www.tronix365.in" . rtrim($cleanPath, '/');
if ($cleanPath === '/e-commerse' || $cleanPath === '/e-commerse/') {
    $url = "https://www.tronix365.in/e-commerse/";
}
$extraHead = "";
$ssrBody = "";

function buildProductSsrBody($product, $baseUrl, $canonicalUrl, $imageUrl, $descRaw, $sku) {
    $name = escapeMeta($product['title'] ?? '');
    $cat = trim((string)($product['category'] ?? 'Electronics')) ?: 'Electronics';
    $catSlug = phpNormalize($cat);
    $catLink = "$baseUrl/category/$catSlug";
    $price = isset($product['price']) ? number_format((float)$product['price'], 2, '.', '') : '0.00';
    $stock = isset($product['stock']) ? (int)$product['stock'] : 0;
    $stockLabel = $stock > 0 ? 'In Stock' : 'Out of Stock';

    $html = "<main style=\"background:#09090b;color:#f4f4f5;font-family:system-ui,sans-serif;padding:24px;max-width:1100px;margin:0 auto;\">\n"
        . "  <nav aria-label=\"Breadcrumb\"><a href=\"" . escapeMeta("$baseUrl/") . "\">Home</a> &gt; "
        . "<a href=\"" . escapeMeta($catLink) . "\">" . escapeMeta($cat) . "</a> &gt; "
        . "<span>$name</span></nav>\n"
        . "  <h1>$name</h1>\n"
        . "  <img src=\"" . escapeMeta($imageUrl) . "\" alt=\"$name\" width=\"400\" height=\"400\" />\n"
        . "  <p><strong>Price:</strong> &#8377;$price INR | <strong>Availability:</strong> $stockLabel | <strong>SKU:</strong> " . escapeMeta($sku) . "</p>\n"
        . "  <section><h2>Product Description</h2><p>" . escapeMeta($descRaw) . "</p></section>\n";

    $specs = $product['specs'] ?? null;
    if (is_string($specs)) {
        $decodedSpecs = json_decode($specs, true);
        if (is_array($decodedSpecs)) {
            $specs = $decodedSpecs;
        }
    }
    if (is_array($specs) && !empty($specs)) {
        $rows = '';
        foreach ($specs as $k => $v) {
            if (is_array($v)) {
                $sk = $v['key'] ?? ($v[0] ?? '');
                $sv = $v['value'] ?? ($v[1] ?? '');
            } else {
                $sk = $k;
                $sv = $v;
            }
            if ($sk !== '' && $sv !== '') {
                $rows .= "<tr><th>" . escapeMeta((string)$sk) . "</th><td>" . escapeMeta((string)$sv) . "</td></tr>\n";
            }
        }
        if ($rows !== '') {
            $html .= "  <section><h2>Technical Specifications</h2><table><tbody>\n$rows</tbody></table></section>\n";
        }
    }

    $html .= "  <section><h2>Delivery &amp; Returns</h2><p>Next-day delivery in Pune (411xxx). Express delivery across India in 2–5 business days. 5-day return policy.</p></section>\n"
        . "  <p><a href=\"" . escapeMeta($canonicalUrl) . "\">$name</a> | <a href=\"" . escapeMeta("$baseUrl/shop") . "\">Browse All Components</a></p>\n"
        . "</main>";
    return $html;
}

function loadFastSsrProducts($pdo) {
    if ($pdo) {
        try {
            $stmt = $pdo->query("SELECT title, category, price, stock FROM products WHERE COALESCE(is_price_pending, FALSE) = FALSE AND price > 0 ORDER BY id DESC LIMIT 120");
            $rows = $stmt->fetchAll();
            if (is_array($rows) && !empty($rows)) {
                return $rows;
            }
        } catch (Throwable $e) {
            // Fall through to fast disk JSON
        }
    }
    $jsonPath = __DIR__ . '/products_metadata.json';
    if (file_exists($jsonPath)) {
        $data = json_decode(file_get_contents($jsonPath), true);
        if (is_array($data)) {
            return $data;
        }
    }
    return [];
}

function buildCatalogSsrBody($heading, $summary, $baseUrl, $products, $categorySlugFilter = null) {
    $itemsHtml = '';
    $count = 0;
    foreach ($products as $p) {
        $pTitle = trim((string)($p['title'] ?? ''));
        if ($pTitle === '') continue;
        $pCat = trim((string)($p['category'] ?? ''));
        if ($categorySlugFilter !== null && phpNormalize($pCat) !== $categorySlugFilter) {
            continue;
        }
        $slug = phpNormalize($pTitle);
        if ($slug === '') continue;
        $price = isset($p['price']) ? number_format((float)$p['price'], 2, '.', '') : '';
        $priceStr = $price !== '' ? " — &#8377;$price" : '';
        $itemsHtml .= "    <li><a href=\"" . escapeMeta("$baseUrl/product/$slug") . "\">" . escapeMeta($pTitle) . "$priceStr</a></li>\n";
        $count++;
        if ($count >= 48) break;
    }

    $listBlock = $itemsHtml !== '' ? "  <section><h2>Products</h2><ul>\n$itemsHtml  </ul></section>\n" : "";
    return "<main style=\"background:#09090b;color:#f4f4f5;font-family:system-ui,sans-serif;padding:24px;max-width:1100px;margin:0 auto;\">\n"
        . "  <nav><a href=\"" . escapeMeta("$baseUrl/") . "\">Home</a> | <a href=\"" . escapeMeta("$baseUrl/shop") . "\">Shop</a> | <a href=\"" . escapeMeta("$baseUrl/categories") . "\">Categories</a> | <a href=\"" . escapeMeta("$baseUrl/blogs") . "\">Blogs</a></nav>\n"
        . "  <h1>" . escapeMeta($heading) . "</h1>\n"
        . "  <p>" . escapeMeta($summary) . "</p>\n"
        . $listBlock
        . "</main>";
}

// Helper to sanitize text for meta tags
function escapeMeta($text) {
    return htmlspecialchars(strip_tags(trim($text)), ENT_QUOTES, 'UTF-8');
}

// Dynamic fallback description generator
function phpGenerateDescription($title, $category) {
    $voltage = '';
    if (preg_match('/(\d+(?:\.\d+)?)\s*[Vv]\b/', $title, $matches)) {
        $voltage = $matches[0];
    }
    
    $voltageStr = $voltage ? "operating at a stable $voltage" : "with standard operating voltage";
    $cat = $category ? $category : "Electronics";
    
    $desc = "The " . $title . " is a professional-grade " . strtolower($cat) . " component $voltageStr, designed for reliable and high-performance electronics prototyping.";
    
    if ($cat === "Development Boards") {
        $desc .= " Ideal for custom IoT systems, microcontroller programming, and smart home automation projects.";
    } elseif ($cat === "Sensors") {
        $desc .= " Perfect for real-time environment monitoring, telemetry collection, and robotic sensory inputs.";
    } elseif ($cat === "Modules") {
        $desc .= " Engineered for clean breadboard integration, wireless communication routing, or device expansion setups.";
    } else {
        $desc .= " Perfect for student learning labs, custom PCB designs, and advanced DIY electronics experiments.";
    }
    
    return $desc;
}

// 2. Legacy Route Redirects
if ($path === 'products') {
    header("HTTP/1.1 301 Moved Permanently");
    header("Location: $baseUrl/shop");
    exit;
}
if (preg_match('/^products\/(.+)$/', $path, $legacyMatch)) {
    header("HTTP/1.1 301 Moved Permanently");
    header("Location: $baseUrl/product/" . $legacyMatch[1]);
    exit;
}

// 3. Route Matching
if (preg_match('/^product\/([a-zA-Z0-9_-]+)$/', $path, $matches)) {
    // Product Page
    $slugOrId = $matches[1];
    $isId = ctype_digit($slugOrId);
    
    // Known legacy Google-indexed product URL aliases -> 301 redirect to active canonical product slugs
    $legacyAliases = [
        'oled-display-module' => '096-inch-i2ciic-4-pin-oled-display-module-white',
        'toy-motor' => 'dc3-6v-diy-toy-motor',
    ];
    if (isset($legacyAliases[$slugOrId])) {
        header("HTTP/1.1 301 Moved Permanently");
        header("Location: $baseUrl/product/" . $legacyAliases[$slugOrId]);
        exit;
    }
    
    $product = null;
    
    // 1. Direct query database (highly available, bypasses Render sleep)
    if ($pdo) {
        try {
            if ($isId) {
                $stmt = $pdo->prepare("SELECT * FROM products WHERE id = :id");
                $stmt->execute(['id' => $slugOrId]);
                $product = $stmt->fetch();
            } else {
                $stmt = $pdo->query("SELECT * FROM products");
                $allProds = $stmt->fetchAll();
                $target = phpNormalize($slugOrId);
                $targetLegacy = phpNormalizeLegacy($slugOrId);
                foreach ($allProds as $p) {
                    if (!empty($p['title']) && (phpNormalize($p['title']) === $target || phpNormalizeLegacy($p['title']) === $targetLegacy)) {
                        $product = $p;
                        break;
                    }
                    if (!empty($p['skv']) && strcasecmp($p['skv'], $slugOrId) === 0) {
                        $product = $p;
                        break;
                    }
                }
            }
        } catch (Throwable $e) {
            $product = null;
        }
    }

    // 2. Fallback: Exact match in local metadata JSON
    $jsonData = null;
    if (!$product) {
        $jsonPath = __DIR__ . '/products_metadata.json';
        if (file_exists($jsonPath)) {
            $jsonData = json_decode(file_get_contents($jsonPath), true);
            if (is_array($jsonData)) {
                $target = phpNormalize($slugOrId);
                $targetLegacy = phpNormalizeLegacy($slugOrId);
                foreach ($jsonData as $item) {
                    if ($isId) {
                        if (isset($item['id']) && $item['id'] == $slugOrId) {
                            $product = $item;
                            break;
                        }
                    } else {
                        if (
                            (isset($item['slug']) && strcasecmp($item['slug'], $slugOrId) === 0)
                            || (!empty($item['title']) && (phpNormalize($item['title']) === $target || phpNormalizeLegacy($item['title']) === $targetLegacy))
                        ) {
                            $product = $item;
                            break;
                        }
                    }
                }
            }
        }
    }

    // 3. Fallback: Fetch live product from FastAPI backend before attempting fuzzy matching
    if (!$product) {
        $fetchUrl = $isId ? "$apiUrl/products/$slugOrId" : "$apiUrl/products/slug/$slugOrId";
        $response = fetchUrl($fetchUrl, 5.0);
        if ($response) {
            $product = json_decode($response, true);
        }
    }

    // 4. Last resort: Fuzzy keyword match in local metadata JSON for legacy URLs
    if (!$product && !$isId && is_array($jsonData)) {
        $terms = array_filter(explode('-', $slugOrId), function($t) { return strlen($t) >= 3; });
        if (!empty($terms)) {
            foreach ($jsonData as $item) {
                $itemSlug = $item['slug'] ?? '';
                $matchedCount = 0;
                foreach ($terms as $t) {
                    if (strpos($itemSlug, $t) !== false) {
                        $matchedCount++;
                    }
                }
                if ($matchedCount === count($terms)) {
                    $product = $item;
                    break;
                }
            }
        }
    }
    
    if ($product) {
        $canonicalSlug = phpNormalize($product['title']);
        // If accessed via numeric ID or unnormalized slug, 301 redirect to canonical slug
        if ($isId || $slugOrId !== $canonicalSlug) {
            header("HTTP/1.1 301 Moved Permanently");
            header("Location: $baseUrl/product/$canonicalSlug");
            exit;
        }
        $url = "$baseUrl/product/$canonicalSlug";
        $ogType = "product";
        $pName = escapeMeta($product['title']);
        // Format title intelligently with Buy Online
        $title = "$pName | Buy Online | Tronix365";
        
        // Dynamic fallback description check
        $descRaw = (!empty($product['description']) && strlen(trim($product['description'])) >= 30) ? $product['description'] : phpGenerateDescription($product['title'], $product['category'] ?? 'Electronics');
        $description = escapeMeta(substr($descRaw, 0, 160));
        
        $isPlaceholder = empty($product['image']) || strpos($product['image'], 'placehold.co') !== false || strpos($product['image'], 'No+Image') !== false || strpos($product['image'], 'No Image') !== false || strpos($product['image'], 'data:') === 0;
        
        if ($isPlaceholder) {
            $image = $baseUrl . "/Tronix3650final_circular.png";
        } else {
            $rawImg = $product['image'];
            // If image accidentally points to localhost/127.0.0.1, convert to public API URL
            if (strpos($rawImg, 'localhost') !== false || strpos($rawImg, '127.0.0.1') !== false) {
                $parsedImgPath = parse_url($rawImg, PHP_URL_PATH);
                $rawImg = $parsedImgPath ? "$apiUrl/" . ltrim($parsedImgPath, '/') : "$baseUrl/Tronix3650final_circular.png";
            }
            // Check if absolute URL or relative
            $image = (strpos($rawImg, 'http') === 0) ? $rawImg : "$apiUrl/" . ltrim($rawImg, '/');
            // Encode spaces to satisfy Schema.org URI validation
            $image = str_replace(' ', '%20', $image);
        }
        
        // Fetch reviews from database to build schema
        $reviews = [];
        if ($pdo) {
            try {
                $stmt = $pdo->prepare("SELECT user_name, rating, comment FROM reviews WHERE product_id = :product_id");
                $stmt->execute(['product_id' => $product['id']]);
                $reviews = $stmt->fetchAll();
            } catch (Throwable $e) {
                $reviews = [];
            }
        }

        $ratingCount = count($reviews);
        $ratingSum = 0;
        $schemaReviews = [];
        foreach ($reviews as $rev) {
            $ratingSum += $rev['rating'];
            $schemaReviews[] = [
                "@type" => "Review",
                "author" => [
                    "@type" => "Person",
                    "name" => !empty($rev['user_name']) ? escapeMeta($rev['user_name']) : "Verified Buyer"
                ],
                "reviewRating" => [
                    "@type" => "Rating",
                    "ratingValue" => $rev['rating'],
                    "bestRating" => 5,
                    "worstRating" => 1
                ],
                "reviewBody" => !empty($rev['comment']) ? escapeMeta($rev['comment']) : "Excellent product, works perfectly."
            ];
        }

        // Build Schema.org Product JSON-LD
        // Fix SKU generation by converting to uppercase first and collapsing hyphens with dynamic prefix
        $prefix = "TRX-" . (!empty($product['category']) ? strtoupper(substr(preg_replace('/[^A-Za-z]/', '', $product['category']), 0, 3)) : "MSC");
        $sku = !empty($product['skv']) ? $product['skv'] : $prefix . "-" . trim(preg_replace('/[^A-Z0-9]+/', '-', strtoupper($pName)), '-');
        $stockStatus = (($product['stock'] ?? 0) > 0) ? "https://schema.org/InStock" : "https://schema.org/OutOfStock";
        
        $productSchema = [
            "@context" => "https://schema.org",
            "@type" => "Product",
            "name" => $pName,
            "description" => escapeMeta($descRaw),
            "category" => escapeMeta($product['category'] ?? 'Electronics'),
            "sku" => $sku,
            "brand" => [
                "@type" => "Brand",
                "name" => "Tronix365"
            ],
            "offers" => [
                "@type" => "Offer",
                "url" => $url,
                "priceCurrency" => "INR",
                "price" => $product['price'],
                "priceValidUntil" => date('Y-m-d', strtotime('+1 year')),
                "validFrom" => "2026-01-01",
                "itemCondition" => "https://schema.org/NewCondition",
                "availability" => $stockStatus,
                "shippingDetails" => [
                    [
                        "@type" => "OfferShippingDetails",
                        "shippingRate" => [
                            "@type" => "MonetaryAmount",
                            "value" => 49,
                            "currency" => "INR"
                        ],
                        "shippingDestination" => [
                            "@type" => "DefinedRegion",
                            "addressCountry" => "IN",
                            "addressRegion" => "Maharashtra",
                            "postalCodeRange" => [
                                "@type" => "PostalCodeRangeSpecification",
                                "postalCodeBegin" => "411001",
                                "postalCodeEnd" => "411099"
                            ]
                        ],
                        "deliveryTime" => [
                            "@type" => "ShippingDeliveryTime",
                            "handlingTime" => [
                                "@type" => "QuantitativeValue",
                                "minValue" => 0,
                                "maxValue" => 0,
                                "unitCode" => "DAY"
                            ],
                            "transitTime" => [
                                "@type" => "QuantitativeValue",
                                "minValue" => 0,
                                "maxValue" => 1,
                                "unitCode" => "DAY"
                            ]
                        ]
                    ],
                    [
                        "@type" => "OfferShippingDetails",
                        "shippingRate" => [
                            "@type" => "MonetaryAmount",
                            "value" => 69,
                            "currency" => "INR"
                        ],
                        "shippingDestination" => [
                            "@type" => "DefinedRegion",
                            "addressCountry" => "IN"
                        ],
                        "deliveryTime" => [
                            "@type" => "ShippingDeliveryTime",
                            "handlingTime" => [
                                "@type" => "QuantitativeValue",
                                "minValue" => 0,
                                "maxValue" => 1,
                                "unitCode" => "DAY"
                            ],
                            "transitTime" => [
                                "@type" => "QuantitativeValue",
                                "minValue" => 2,
                                "maxValue" => 5,
                                "unitCode" => "DAY"
                            ]
                        ]
                    ]
                ],
                "hasMerchantReturnPolicy" => [
                    "@type" => "MerchantReturnPolicy",
                    "applicableCountry" => "IN",
                    "returnPolicyCategory" => "https://schema.org/MerchantReturnFiniteReturnWindow",
                    "merchantReturnDays" => 5,
                    "returnMethod" => "https://schema.org/ReturnByMail",
                    "returnFees" => "https://schema.org/ReturnShippingFees",
                    "returnShippingFeesAmount" => [
                        "@type" => "MonetaryAmount",
                        "value" => 69,
                        "currency" => "INR"
                    ]
                ]
            ]
        ];

        // Include aggregateRating and review only when real verified customer reviews exist
        if ($ratingCount > 0) {
            $averageRating = round($ratingSum / $ratingCount, 1);
            $productSchema["aggregateRating"] = [
                "@type" => "AggregateRating",
                "ratingValue" => $averageRating,
                "reviewCount" => $ratingCount,
                "bestRating" => "5",
                "worstRating" => "1"
            ];
            $productSchema["review"] = $schemaReviews;
        }

        // Always include image (using fallback store logo if placeholder) to comply with Google Search rules
        $productSchema["image"] = $image;
        
        // Build BreadcrumbList JSON-LD
        $breadcrumbSchema = [
            "@context" => "https://schema.org",
            "@type" => "BreadcrumbList",
            "itemListElement" => [
                [
                    "@type" => "ListItem",
                    "position" => 1,
                    "name" => "Home",
                    "item" => "$baseUrl/"
                ],
                [
                    "@type" => "ListItem",
                    "position" => 2,
                    "name" => $product['category'],
                    "item" => "$baseUrl/category/" . strtolower(str_replace(' ', '-', $product['category']))
                ],
                [
                    "@type" => "ListItem",
                    "position" => 3,
                    "name" => $pName,
                    "item" => $url
                ]
            ]
        ];
        
        $extraHead .= "\n<script type=\"application/ld+json\">" . json_encode($productSchema) . "</script>";
        $extraHead .= "\n<script type=\"application/ld+json\">" . json_encode($breadcrumbSchema) . "</script>";
        $ssrBody = buildProductSsrBody($product, $baseUrl, $url, $image, $descRaw, $sku);
    } else {
        // Product Not Found -> True HTTP 404 status (prevents Soft 404 in Search Console)
        http_response_code(404);
        $title = "Product Not Found | Tronix365";
        $description = "The requested electronic component could not be found or has been discontinued at Tronix365.";
        $robotsDirective = "noindex, follow";
        $includeCanonical = false;
        $ssrBody = "<main style=\"background:#09090b;color:#f4f4f5;font-family:system-ui,sans-serif;padding:24px;max-width:900px;margin:0 auto;\"><h1>Product Not Found</h1><p>" . escapeMeta($description) . "</p><p><a href=\"" . escapeMeta("$baseUrl/shop") . "\">Browse All Products</a></p></main>";
    }
} else if (preg_match('/^category\/([a-zA-Z0-9_-]+)$/', $path, $matches)) {
    // Category Page
    $catSlug = strtolower($matches[1]);
    $url = "$baseUrl/category/$catSlug";
    $categorySeo = [
        'sensors' => [
            'title' => 'Electronic Sensors - Ultrasonic, Temperature, IR Sensors',
            'desc' => 'Shop high-quality ultrasonic, temperature, humidity, IR, and obstacle sensors for your microcontrollers. Best prices in India with fast delivery.',
            'faqs' => [
                ['q' => 'What are sensors in electronics?', 'a' => 'Sensors are devices that detect changes in the physical environment (like temperature, distance, light, motion) and convert them into electrical signals that microcontrollers like Arduino can read.'],
                ['q' => 'Can I use these sensors with ESP32 or Raspberry Pi?', 'a' => 'Yes, most sensors are compatible with Arduino, ESP32, ESP8266, and Raspberry Pi operating at 3.3V or 5V.']
            ]
        ],
        'development-boards' => [
            'title' => 'Microcontroller & Development Boards - Arduino, Raspberry Pi',
            'desc' => 'Get authentic Arduino Uno, Raspberry Pi, and other microcontroller development boards. Perfect for students, developers, and electronics hobbyists.',
            'faqs' => [
                ['q' => 'What is the difference between Arduino and Raspberry Pi?', 'a' => 'Arduino is a microcontroller board designed for executing simple code and interacting with sensors directly. Raspberry Pi is a full single-board computer running an OS, suitable for heavy computations and IoT projects.']
            ]
        ],
        'modules' => [
            'title' => 'Electronic Modules & IoT Boards - WiFi, Bluetooth, Relay',
            'desc' => 'Buy high-performance ESP32 development boards, NodeMCU ESP8266, and WiFi modules for IoT and smart home projects at Tronix365.',
            'faqs' => [
                ['q' => 'Does the ESP32 board support Bluetooth and WiFi?', 'a' => 'Yes, ESP32 has integrated Wi-Fi and Bluetooth capabilities, making it ideal for remote monitoring and IoT applications.']
            ]
        ],
        'motors' => [
            'title' => 'Robotics Parts & Motors - Servos, Gear Motors, Steppers',
            'desc' => 'Explore robotics components, SG90 servo motor, DC gear motor, and accessories. Build your next robotic arm or rover with Tronix365.',
            'faqs' => [
                ['q' => 'What is an SG90 servo motor?', 'a' => 'The SG90 is a lightweight micro-servo motor that rotates 180 degrees, commonly used in small RC planes, robotics, and servo control projects.']
            ]
        ],
        'battery' => [
            'title' => 'Li-Po & Lithium-Ion Rechargeable Batteries',
            'desc' => 'High capacity, safe lithium polymer (Li-Po) and lithium-ion batteries. Lightweight power solutions for drones, RC planes, and portable devices.',
            'faqs' => [
                ['q' => 'How do I safely charge Li-Po batteries?', 'a' => 'Always use a dedicated Li-Po balance charger and never leave batteries charging unattended.']
            ]
        ],
        'displays' => [
            'title' => 'IoT Display Modules - OLED, LCD, I2C Displays',
            'desc' => 'Discover essential electronics modules including OLED displays, I2C screens, and relay control boards. Easy interface with your smart projects.',
            'faqs' => [
                ['q' => 'How do I interface an OLED display with Arduino?', 'a' => 'Most OLED modules use the I2C interface (SDA/SCL pins) and can be programmed using libraries like Adafruit SSD1306 in the Arduino IDE.']
            ]
        ],
        'relays' => [
            'title' => 'Relay Modules & Switch Controllers',
            'desc' => 'Buy 1-channel, 2-channel, 4-channel, and 8-channel relay modules for Arduino, ESP32, and home automation IoT projects with fast shipping in India.',
            'faqs' => [
                ['q' => 'What is a relay module used for?', 'a' => 'Relay modules allow low-voltage microcontrollers like Arduino to safely switch high-voltage AC/DC appliances on and off.']
            ]
        ],
        'led' => [
            'title' => 'LEDs, Displays & Optoelectronics',
            'desc' => 'Shop RGB LEDs, LED matrices, indicator LEDs, and display drivers for electronic prototyping and hardware design at Tronix365.',
            'faqs' => []
        ],
        'wheels' => [
            'title' => 'Robotics Wheels, Chassis & Accessories',
            'desc' => 'High traction robot wheels, omni-wheels, motor couplings, and robot chassis components for RC cars and robotics competitions.',
            'faqs' => []
        ],
        'socket' => [
            'title' => 'IC Sockets, Headers & Breadboard Connectors',
            'desc' => 'DIP IC sockets, female headers, male pin headers, and prototyping socket hardware for custom PCB assembly.',
            'faqs' => []
        ],
        'connector' => [
            'title' => 'Electronic Connectors, JST & Terminal Blocks',
            'desc' => 'Shop JST connectors, screw terminal blocks, DC power jacks, and wire connectors for secure electronic connections.',
            'faqs' => []
        ],
        'keypad' => [
            'title' => 'Membrane Keypads & Matrix Switch Modules',
            'desc' => '4x4 matrix keypads, 3x4 membrane switches, and tactile push button modules for microcontroller user input.',
            'faqs' => []
        ],
        'switches' => [
            'title' => 'Tactile Switches, Toggle Switches & Push Buttons',
            'desc' => 'Micro switches, tactile push buttons, slide switches, and rocker power switches for electronic circuit designs.',
            'faqs' => []
        ],
        'cables' => [
            'title' => 'Jumper Wires, Ribbon Cables & USB Cables',
            'desc' => 'Male-to-male, male-to-female, female-to-female jumper wires, breadboard cables, and programming cables.',
            'faqs' => []
        ],
        'miscellaneous' => [
            'title' => 'Miscellaneous Electronics & Prototyping Parts',
            'desc' => 'Curated collection of essential maker components, passive parts, hardware accessories, and DIY electronics supplies.',
            'faqs' => []
        ],
        'other' => [
            'title' => 'Specialty Electronic Components & Hardware',
            'desc' => 'Unique components and specialized hardware modules for custom electronics builds and educational labs at Tronix365.',
            'faqs' => []
        ]
    ];
    
    if (isset($categorySeo[$catSlug])) {
        $catData = $categorySeo[$catSlug];
        $title = $catData['title'] . " | Tronix365";
        $description = $catData['desc'];
        
        if (!empty($catData['faqs'])) {
            $mainEntity = [];
            foreach ($catData['faqs'] as $faq) {
                $mainEntity[] = [
                    "@type" => "Question",
                    "name" => $faq['q'],
                    "acceptedAnswer" => [
                        "@type" => "Answer",
                        "text" => $faq['a']
                    ]
                ];
            }
            $faqSchema = [
                "@context" => "https://schema.org",
                "@type" => "FAQPage",
                "mainEntity" => $mainEntity
            ];
            $extraHead .= "\n<script type=\"application/ld+json\">" . json_encode($faqSchema) . "</script>";
        }
    } else {
        // Dynamic fallback for any unlisted category to prevent duplicate homepage metadata
        $catName = ucwords(str_replace('-', ' ', $catSlug));
        $title = "$catName - Electronic Components & Modules | Tronix365";
        $description = "Browse high-quality $catName components, electronic prototyping parts, and robotics hardware at Tronix365. Fast delivery across India.";
    }
    
    // Breadcrumbs Schema for Category Page
    $catBreadcrumb = [
        "@context" => "https://schema.org",
        "@type" => "BreadcrumbList",
        "itemListElement" => [
            [
                "@type" => "ListItem",
                "position" => 1,
                "name" => "Home",
                "item" => "$baseUrl/"
            ],
            [
                "@type" => "ListItem",
                "position" => 2,
                "name" => ucwords(str_replace('-', ' ', $catSlug)),
                "item" => $url
            ]
        ]
    ];
    $extraHead .= "\n<script type=\"application/ld+json\">" . json_encode($catBreadcrumb) . "</script>";
    $ssrCatHeading = isset($categorySeo[$catSlug]) ? $categorySeo[$catSlug]['title'] : ucwords(str_replace('-', ' ', $catSlug));
    $ssrBody = buildCatalogSsrBody($ssrCatHeading, $description, $baseUrl, loadFastSsrProducts($pdo), $catSlug);
} else if ($path === 'shop') {
    $url = "$baseUrl/shop";
    $title = "Shop Electronic Components Online | Tronix365";
    $description = "Browse our full catalog of microcontrollers, IoT boards, sensors, motors, and robotics parts. Filter by category, price, and search term.";
    $ssrBody = buildCatalogSsrBody("Shop Electronic Components Online | Tronix365", $description, $baseUrl, loadFastSsrProducts($pdo));
} else if ($path === '' || $path === 'index.php') {
    $ssrBody = buildCatalogSsrBody("Tronix365 — Buy Electronic Components, Arduino, ESP32 & Sensors Online India", $description, $baseUrl, loadFastSsrProducts($pdo));
} else if ($path === 'categories') {
    $url = "$baseUrl/categories";
    $title = "Browse Components Categories | Tronix365";
    $description = "Find the perfect microcontrollers, development boards, sensors, and robotics parts for your project categorized for easy browsing.";
} else if ($path === 'tower-orders') {
    $url = "$baseUrl/tower-orders";
    $title = "Tower Order & On-Demand Sourcing | Tronix365";
    $description = "Place Tower Orders for high-volume, custom, or made-to-order industrial electronics. Directly connected with manufacturing plants.";
} else if ($path === 'blogs') {
    $url = "$baseUrl/blogs";
    $title = "Engineering & Tech Blog | Hardware Tutorials & IoT Guides | Tronix365";
    $description = "Deep dive electronics tutorials, Raspberry Pi & ESP32 guides, circuit schematics, pinouts, and hardware reviews written by engineers at Tronix365.";
} else if (preg_match('/^blog\/([a-zA-Z0-9_-]+)$/', $path, $matches)) {
    $blogSlug = $matches[1];
    $url = "$baseUrl/blog/$blogSlug";
    $readableBlog = ucwords(str_replace('-', ' ', $blogSlug));
    $title = "$readableBlog | Engineering Guide | Tronix365";
    $description = "Read our comprehensive engineering tutorial on $readableBlog with circuit diagrams and code implementation at Tronix365.";
} else if ($path === 'about') {
    $url = "$baseUrl/about";
    $title = "About Us | Tronix365";
    $description = "Learn about Tronix365, our mission, guaranteed quality, and expert technical support for electronics makers and hobbyists.";
} else if ($path === 'contact') {
    $url = "$baseUrl/contact";
    $title = "Contact Us | Tronix365";
    $description = "Get in touch with Tronix365 support for product questions, order help, and sales. Contact via email, phone, or live form.";
} else if ($path === 'terms') {
    $url = "$baseUrl/terms";
    $title = "Terms & Conditions | Tronix365";
    $description = "Read the terms and conditions for purchasing genuine electronic components and using the Tronix365 platform.";
} else if ($path === 'privacy') {
    $url = "$baseUrl/privacy";
    $title = "Privacy Policy | Tronix365";
    $description = "Review the privacy policy of Tronix365. We protect your personal data and ensure secure transactions.";
} else if ($path === 'return-refund') {
    $url = "$baseUrl/return-refund";
    $title = "Return & Refund Policy | Tronix365";
    $description = "Read the return and refund policy for genuine electronic components, development boards, and modules at Tronix365.";
} else if (preg_match('/^(cart|checkout|dashboard|admin|login|signup|order|orders|invoice|payment)/', $path)) {
    // Block private / checkout pages from search indexing
    $robotsDirective = "noindex, nofollow";
    $includeCanonical = false;
}

// 3. Load React build file index.html
$html = file_get_contents('index.html');

// 4. Strip default static tags from index.html so crawlers never see duplicate canonical/robots/meta tags
$stripPatterns = [
    '/<title>.*?<\/title>/is',
    '/<meta\s+name=["\']description["\'][^>]*>/i',
    '/<meta\s+name=["\']robots["\'][^>]*>/i',
    '/<link\s+rel=["\']canonical["\'][^>]*>/i',
    '/<meta\s+property=["\']og:(?:type|url|title|description|image)["\'][^>]*>/i',
    '/<meta\s+name=["\']twitter:(?:card|url|title|description|image)["\'][^>]*>/i',
];
$html = preg_replace($stripPatterns, '', $html);

$canonicalLine = $includeCanonical
    ? "\n  <link rel=\"canonical\" href=\"" . htmlspecialchars($url) . "\" />"
    : "";

// 5. Inject dynamic SEO tags
$metaReplacement = "
  <title>" . htmlspecialchars($title) . "</title>
  <meta name=\"description\" content=\"" . htmlspecialchars($description) . "\" />
  <meta name=\"robots\" content=\"" . htmlspecialchars($robotsDirective) . "\" />" . $canonicalLine . "
  
  <meta property=\"og:title\" content=\"" . htmlspecialchars($title) . "\" />
  <meta property=\"og:description\" content=\"" . htmlspecialchars($description) . "\" />
  <meta property=\"og:image\" content=\"" . htmlspecialchars($image) . "\" />
  <meta property=\"og:url\" content=\"" . htmlspecialchars($url) . "\" />
  <meta property=\"og:type\" content=\"" . htmlspecialchars($ogType) . "\" />
  
  <meta name=\"twitter:card\" content=\"summary_large_image\" />
  <meta name=\"twitter:url\" content=\"" . htmlspecialchars($url) . "\" />
  <meta name=\"twitter:title\" content=\"" . htmlspecialchars($title) . "\" />
  <meta name=\"twitter:description\" content=\"" . htmlspecialchars($description) . "\" />
  <meta name=\"twitter:image\" content=\"" . htmlspecialchars($image) . "\" />
" . $extraHead;

// Inject meta replacement inside head
$html = str_replace('<head>', "<head>" . $metaReplacement, $html);

// Inject semantic SSR fallback inside #root (replaced by React on mount)
if ($ssrBody !== '') {
    $html = str_replace('<div id="root"></div>', '<div id="root">' . $ssrBody . '</div>', $html);
}

// 6. Output modified HTML
echo $html;
?>
