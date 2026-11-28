
document.addEventListener('DOMContentLoaded', () => {
    const menuButton = document.getElementById('mobile-menu-button');
    const sidebar = document.getElementById('sidebar');
    const sidebarOverlay = document.getElementById('sidebar-overlay');

    const openSidebar = () => {
        document.body.classList.add('sidebar-open');

        if (menuButton) {
            menuButton.setAttribute('aria-expanded', 'true');
            menuButton.setAttribute('aria-label', 'Fechar menu');
        }

        if (sidebarOverlay) {
            sidebarOverlay.setAttribute('aria-hidden', 'false');
        }
    };

    const closeSidebar = () => {
        document.body.classList.remove('sidebar-open');

        if (menuButton) {
            menuButton.setAttribute('aria-expanded', 'false');
            menuButton.setAttribute('aria-label', 'Abrir menu');
        }

        if (sidebarOverlay) {
            sidebarOverlay.setAttribute('aria-hidden', 'true');
        }
    };

    const toggleSidebar = () => {
        const isOpen = document.body.classList.contains('sidebar-open');

        if (isOpen) {
            closeSidebar();
        } else {
            openSidebar();
        }
    };

    if (menuButton) {
        menuButton.addEventListener('click', toggleSidebar);
    }

    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeSidebar);
    }

    if (sidebar) {
        const navigationLinks = sidebar.querySelectorAll(
            '.nav-link:not(.nav-link-disabled)'
        );

        navigationLinks.forEach((link) => {
            link.addEventListener('click', closeSidebar);
        });
    }

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeSidebar();
        }
    });

    window.addEventListener('resize', () => {
        if (window.innerWidth > 760) {
            closeSidebar();
        }
    });
});
