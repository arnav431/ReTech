// Shop functionality
class ShopManager {
    constructor() {
        this.products = [];
        this.categories = [];
        this.filteredProducts = [];
        this.currentCategory = 'all';
        this.searchQuery = '';
        this.cart = [];
        this.favorites = [];
        this.init();
    }

    async init() {
        await this.loadProducts();
        this.setupEventListeners();
        this.filterProducts();
        this.renderCategories();
    }

    async loadProducts() {
        try {
            const response = await fetch('/api/shop/products');
            if (response.status === 401) return location.assign('/login');
            const data = await response.json();
            this.products = data.products;
            this.categories = data.categories;
            this.filteredProducts = [...this.products];
            this.cart = data.saved.cart;
            this.favorites = data.saved.favourites;
        } catch {
            this.showNotification('Catalog unavailable. Refresh to try again.');
        }
    }

    setupEventListeners() {
        const refresh = async () => {
            await this.loadProducts();
            this.filterProducts();
        };
        window.addEventListener('pageshow', event => {
            if (event.persisted) refresh();
        });
        if ('BroadcastChannel' in window) {
            this.listingsChannel = new BroadcastChannel('retech-listings');
            this.listingsChannel.onmessage = refresh;
        }
        // Search functionality
        const searchInput = document.querySelector('.search-bar');
        if (searchInput) {
            this.searchQuery = searchInput.value.trim().toLowerCase();
            searchInput.addEventListener('input', (e) => {
                this.searchQuery = e.target.value.toLowerCase();
                this.filterProducts();
            });
        }

        const openProduct = event => {
            const card = event.target.closest('.product-card');
            if (!card || event.target.closest('button')) return;
            if (event.type === 'click' || event.key === 'Enter') {
                location.assign('/product/' + encodeURIComponent(card.dataset.productId));
            }
        };
        document.addEventListener('click', openProduct);
        document.addEventListener('keydown', openProduct);

        // Category filtering
        document.addEventListener('click', (e) => {
            const button = e.target.closest('.category-btn');
            if (button) {
                e.preventDefault();
                const category = button.dataset.category;
                this.filterByCategory(category);
            }
        });

        // Add to cart functionality
        document.addEventListener('click', (e) => {
            if (e.target.closest('.add-to-cart-btn')) {
                e.preventDefault();
                const productId = e.target.closest('.add-to-cart-btn').dataset.productId;
                this.save('cart', productId);
            }
        });

        // Add to favorites functionality
        document.addEventListener('click', (e) => {
            if (e.target.closest('.add-to-favorites-btn')) {
                e.preventDefault();
                const productId = e.target.closest('.add-to-favorites-btn').dataset.productId;
                this.save('favourites', productId);
            }
        });
    }

                filterProducts() {
                this.filteredProducts = this.products.filter(product => {
                    // Normalize category names for comparison (convert spaces to hyphens)
                    const normalizedProductCategory = product.category.toLowerCase().replace(/\s+/g, '-');
                    const matchesCategory = this.currentCategory === 'all' ||
                                          normalizedProductCategory === this.currentCategory.toLowerCase();
                    const matchesSearch = product.name.toLowerCase().includes(this.searchQuery) ||
                                        product.description.toLowerCase().includes(this.searchQuery) ||
                                        product.brand.toLowerCase().includes(this.searchQuery);

                    return matchesCategory && matchesSearch;
                });

                this.renderProducts();
            }

    filterByCategory(category) {
        this.currentCategory = category;

        this.updateCategoryButtons();
        this.layoutCategories?.();
        this.filterProducts();
    }

    renderProducts() {
        const productsContainer = document.querySelector('.product-grid');
        if (!productsContainer) return;

        if (this.filteredProducts.length === 0) {
            productsContainer.innerHTML = `
                <div class="col-span-full text-center py-12">
                    <div class="text-gray-500 dark:text-gray-400">
                        <svg class="mx-auto h-12 w-12 mb-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.172 16.172a4 4 0 015.656 0M9 12h6m-6-4h6m2 5.291A7.962 7.962 0 0112 15c-2.34 0-4.47-.881-6.08-2.33" />
                        </svg>
                        <p class="text-lg font-medium">No products found</p>
                        <p class="text-sm">Try adjusting your search or filter criteria</p>
                    </div>
                </div>
            `;
            return;
        }

        productsContainer.innerHTML = this.filteredProducts.map(product => this.renderProductCard(product)).join('');
    }

    renderProductCard(product) {
        const escape = value => String(value).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");

        const isFavorite = this.favorites.includes(product.id);
        const isInCart = this.cart.includes(product.id);

        return `
            <div class="product-card rounded-lg overflow-hidden h-[460px] flex flex-col border-2 dark:border-gray-700 border-gray-200 bg-white dark:bg-gray-800 cursor-pointer hover:shadow-lg focus:outline-none focus:ring-2 focus:ring-[#88d889]" data-product-id="${product.id}" tabindex="0" role="button">
                <div class="relative">
                    ${product.discount_percentage > 0 ?
                        `<span class="absolute top-2 right-2 bg-[#88d889] text-white text-xs font-bold px-2 py-1 rounded">-${product.discount_percentage}%</span>` : ''
                    }
                    <img src="${product.image}" alt="${escape(product.name)}" class="w-full h-56 object-contain p-4"/>
                </div>
                <div class="p-4 flex-1 flex flex-col justify-between">
                    <div>
                        <div class="text-xs text-[#88d889] font-medium mb-1">${escape(product.brand)}</div>
                        <h3 class="font-semibold mb-2 text-gray-800 dark:text-white">${escape(product.name)}</h3>
                        <p class="text-sm text-gray-600 dark:text-gray-400">${escape(product.description.split(/\r?\n/)[0])}</p>
                        <div class="flex items-center mt-2">
                            <div class="flex text-yellow-400">
                                ${this.generateStarRating(product.rating)}
                            </div>
                            <span class="text-xs text-gray-500 dark:text-gray-400 ml-1">(${product.reviews})</span>
                        </div>
                    </div>
                    <div class="flex justify-between items-center mt-4">
                        <div>
                            <span class="text-lg font-bold">₹${product.price.toLocaleString()}</span>
                            ${product.original_price > product.price ?
                                `<span class="text-sm text-gray-500 dark:text-gray-400 line-through ml-2">₹${product.original_price.toLocaleString()}</span>` : ''
                            }
                        </div>
                        <div class="flex gap-2">
                            <button class="add-to-favorites-btn bg-[#88d889] text-white p-2 rounded-full hover:bg-[#7ac97b] transition-colors ${isFavorite ? 'bg-red-500 hover:bg-red-600' : ''}" data-product-id="${product.id}" title="${isFavorite ? 'Remove from favorites' : 'Add to favorites'}">
                                <i class="fa-solid fa-heart h-5 w-5" fill="${isFavorite ? 'currentColor' : 'none'}" viewBox="0 0 24 24" stroke="currentColor"></i>
                            </button>
                            <button class="add-to-cart-btn bg-[#88d889] text-white p-2 rounded-full hover:bg-[#7ac97b] transition-colors ${isInCart ? 'bg-blue-500 hover:bg-blue-600' : ''}" data-product-id="${product.id}" title="${isInCart ? 'Already in cart' : 'Add to cart'}">
                                <i class="fa-solid fa-cart-shopping h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor"></i>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;
    }

    generateStarRating(rating) {
        const fullStars = Math.floor(rating);
        const hasHalfStar = rating % 1 !== 0;
        let stars = '';

        for (let i = 0; i < fullStars; i++) {
            stars += '<svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20"><path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z"/></svg>';
        }

        if (hasHalfStar) {
            stars += '<svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20"><defs><linearGradient id="half-star"><stop offset="50%" stop-color="currentColor"/><stop offset="50%" stop-color="transparent"/></linearGradient></defs><path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" fill="url(#half-star)"/></svg>';
        }

        const emptyStars = 5 - fullStars - (hasHalfStar ? 1 : 0);
        for (let i = 0; i < emptyStars; i++) {
            stars += '<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z"/></svg>';
        }

        return stars;
    }

    updateCategoryButtons() {
        document.querySelectorAll('.category-btn').forEach(button => {
            const selected = button.dataset.category === this.currentCategory;
            button.setAttribute('aria-pressed', String(selected));
            button.classList.toggle('bg-[#88d889]', selected);
            button.classList.toggle('text-white', selected);
            button.classList.toggle('bg-[#88d889]/10', !selected);
            button.classList.toggle('text-[#88d889]', !selected);
            button.classList.toggle('hover:bg-[#88d889]/20', !selected);
        });
    }

    renderCategories() {
        const categoriesContainer = document.querySelector('.categories-container');
        if (!categoriesContainer) return;

        const categoryButtons = this.categories.map(category => `
            <button class="category-btn px-4 py-2 rounded-full whitespace-nowrap" data-category="${category.id}">
                <i class="fa-solid ${category.icon} mr-2"></i>
                ${category.name}
            </button>
        `).join('');

        categoriesContainer.innerHTML = categoryButtons;
        this.updateCategoryButtons();
        const toggle = document.getElementById('toggle-categories');
        if (!toggle) return;
        const buttons = [...categoriesContainer.querySelectorAll('.category-btn')];
        let expanded = false;
        const layout = () => {
            if (!buttons.length) return;
            // Measure the full set so the compact row adapts to screen and font size.
            buttons.forEach(button => { button.hidden = false; });
            const top = buttons[0].offsetTop;
            const overflow = buttons.filter(button => button.offsetTop > top);
            toggle.hidden = !overflow.length;
            toggle.setAttribute('aria-expanded', String(expanded));
            toggle.querySelector('span').textContent = expanded ? 'Show fewer' : 'Show all categories';
            toggle.querySelector('i').classList.toggle('rotate-180', expanded);
            if (!expanded) {
                overflow.forEach(button => {
                    button.hidden = button.dataset.category !== this.currentCategory;
                });
            }
        };
        toggle.addEventListener('click', () => {
            expanded = !expanded;
            layout();
        });
        this.layoutCategories = layout;
        let width;
        new ResizeObserver(([entry]) => {
            if (width === entry.contentRect.width) return;
            width = entry.contentRect.width;
            layout();
        }).observe(categoriesContainer);
        layout();
        document.fonts.ready.then(layout);
    }

    async save(kind, id) {
        const list = kind === 'cart' ? this.cart : this.favorites;
        const remove = list.includes(id);
        if (remove && kind === 'cart') return location.assign('/cart');
        try {
            const response = await apiFetch('/api/saved/' + kind + '/' + id, {
                method: 'POST', body: new URLSearchParams(remove ? {remove: '1'} : {})
            });
            if (!response.ok) throw new Error();
            if (remove) list.splice(list.indexOf(id), 1);
            else if (!list.includes(id)) list.push(id);
            this.renderProducts();
            this.showNotification(remove ? 'Removed from favourites' : 'Added to ' + kind, 'success');
        } catch {
            this.showNotification('Unable to save. Refresh and try again.');
        }
    }

    showNotification(message, type = 'info') {
        // Create notification element
        const notification = document.createElement('div');
        notification.className = `fixed top-20 right-4 z-[99999] px-6 py-3 rounded-lg shadow-lg transition-all duration-300 transform translate-x-full ${
            type === 'success' ? 'bg-green-500 text-white' : 'bg-blue-500 text-white'
        }`;
        notification.textContent = message;

        document.body.appendChild(notification);

        // Animate in
        setTimeout(() => {
            notification.classList.remove('translate-x-full');
        }, 100);

        // Remove after 3 seconds
        setTimeout(() => {
            notification.classList.add('translate-x-full');
            setTimeout(() => {
                if (document.body.contains(notification)) {
                    document.body.removeChild(notification);
                }
            }, 300);
        }, 3000);
    }
}

function handlePopupPositioning() {
    const popups = document.querySelectorAll('.popup-alignment, .profile-popup');

    popups.forEach(popup => {
        const rect = popup.getBoundingClientRect();
        const viewportWidth = window.innerWidth;

        // Check if popup goes off-screen to the right
        if (rect.right > viewportWidth) {
            popup.style.left = 'auto';
            popup.style.right = '100%';
            popup.style.marginLeft = '0';
            popup.style.marginRight = '8px';
        }
    });
}

// Initialize shop when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    if (document.querySelector(".product-grid")) new ShopManager();


    // Handle popup positioning
    handlePopupPositioning();

    // Recalculate on window resize
    window.addEventListener('resize', handlePopupPositioning);
});
