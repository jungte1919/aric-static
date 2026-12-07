(() => {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const root = document.documentElement;
  const progressBar = document.getElementById('scroll-progress');
  const backToTop = document.getElementById('back-to-top');
  const mobileMenu = document.querySelector('details.mobile-menu');

  let ticking = false;
  function updateScrollState() {
    ticking = false;
    const scrollY = window.scrollY || window.pageYOffset || 0;
    const docHeight = root.scrollHeight - window.innerHeight;
    const ratio = docHeight > 0 ? Math.min(1, Math.max(0, scrollY / docHeight)) : 0;
    document.body.classList.toggle('is-scrolled', scrollY > 12);
    if (progressBar && !progressBar.classList.contains('is-navigating')) {
      progressBar.style.setProperty('--scroll-progress', ratio.toFixed(4));
    }
    if (backToTop) {
      const visible = scrollY > 420;
      backToTop.classList.toggle('is-visible', visible);
      backToTop.setAttribute('aria-hidden', visible ? 'false' : 'true');
      backToTop.setAttribute('tabindex', visible ? '0' : '-1');
    }
  }

  function requestTick() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(updateScrollState);
    }
  }

  window.addEventListener('scroll', requestTick, { passive: true });
  window.addEventListener('resize', requestTick, { passive: true });
  updateScrollState();

  if (backToTop) {
    backToTop.addEventListener('click', () => {
      window.scrollTo({ top: 0, behavior: reducedMotion ? 'auto' : 'smooth' });
    });
  }

  // Embedded reports can move focus as they initialize, including while still off-screen.
  for (const template of document.querySelectorAll('template[data-embed-report]')) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button embed-load';
    button.textContent = root.lang === 'ko' ? '보고서 불러오기' : 'Load report';
    template.before(button);
    button.addEventListener('click', () => {
      const iframe = template.content.querySelector('iframe');
      template.replaceWith(iframe);
      button.remove();
      iframe.focus({ preventScroll: true });
    }, { once: true });
  }

  if (mobileMenu) {
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && mobileMenu.open) {
        mobileMenu.open = false;
        const summary = mobileMenu.querySelector('summary');
        if (summary) summary.focus();
      }
    });
    document.addEventListener('click', (event) => {
      if (mobileMenu.open && !mobileMenu.contains(event.target)) {
        mobileMenu.open = false;
      }
    });
  }

  /* ========================================================================
     Gliding Top-Navigation Indicator & Directional Page Transitions
     ======================================================================== */
  const desktopMenu = document.querySelector('#header .desktop-menu');
  const navList = desktopMenu ? desktopMenu.querySelector('ul') : null;
  const activeNavLink = navList ? navList.querySelector('a[aria-current="page"]') : null;
  const currentNavIndex = activeNavLink && activeNavLink.dataset.navIndex != null
    ? Number(activeNavLink.dataset.navIndex)
    : -1;

  let indicator = null;
  let navigatingLink = null;

  function moveIndicator(target) {
    if (!indicator || !navList) return;
    if (!target) {
      indicator.style.setProperty('--indicator-w', '0px');
      return;
    }
    const listRect = navList.getBoundingClientRect();
    const linkRect = target.getBoundingClientRect();
    const x = Math.round(linkRect.left - listRect.left);
    const w = Math.round(linkRect.width);
    indicator.style.setProperty('--indicator-x', x + 'px');
    indicator.style.setProperty('--indicator-w', w + 'px');
  }

  if (desktopMenu && navList) {
    indicator = document.createElement('span');
    indicator.className = 'nav-indicator';
    indicator.setAttribute('aria-hidden', 'true');
    navList.appendChild(indicator);
    desktopMenu.classList.add('has-nav-indicator');

    if (activeNavLink) {
      moveIndicator(activeNavLink);
    }
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        if (indicator) indicator.dataset.ready = 'true';
      });
    });

    navList.querySelectorAll('a').forEach((link) => {
      link.addEventListener('mouseenter', () => moveIndicator(link));
      link.addEventListener('focus', () => moveIndicator(link));
    });
    navList.addEventListener('mouseleave', () => moveIndicator(navigatingLink || activeNavLink));
    navList.addEventListener('focusout', (event) => {
      if (!navList.contains(event.relatedTarget)) {
        moveIndicator(navigatingLink || activeNavLink);
      }
    });
    window.addEventListener('resize', () => moveIndicator(navigatingLink || activeNavLink), { passive: true });
  }

  const supportsMpaViewTransitions = 'onpagereveal' in window;

  try {
    const fallbackDir = sessionStorage.getItem('aric-nav-fallback');
    if (fallbackDir) {
      sessionStorage.removeItem('aric-nav-fallback');
      if (!reducedMotion) {
        root.dataset.navDir = fallbackDir;
        root.classList.add('is-entering');
        window.setTimeout(() => root.classList.remove('is-entering'), 360);
      }
    }
  } catch (e) {
    /* ignore storage errors */
  }

  function clearStoredDirection() {
    try {
      sessionStorage.removeItem('aric-nav-dir');
    } catch (e) {
      /* ignore */
    }
  }

  if (supportsMpaViewTransitions) {
    window.addEventListener('pagereveal', () => {
      window.setTimeout(clearStoredDirection, 400);
    }, { once: true });
  } else {
    window.setTimeout(clearStoredDirection, 400);
  }

  window.addEventListener('pageshow', () => {
    root.classList.remove('is-leaving');
    navigatingLink = null;
    if (progressBar) progressBar.classList.remove('is-navigating');
    if (activeNavLink) moveIndicator(activeNavLink);
  });

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

    const link = event.target.closest('a[href]');
    if (!link) return;
    if (link.hasAttribute('download')) return;
    if (link.target && link.target !== '_self') return;

    const rawHref = link.getAttribute('href');
    if (!rawHref || rawHref.startsWith('#') || rawHref.startsWith('mailto:') || rawHref.startsWith('tel:')) return;

    let url;
    try {
      url = new URL(link.href, window.location.href);
    } catch (e) {
      return;
    }
    if (url.origin !== window.location.origin) return;
    if (url.pathname === window.location.pathname && url.search === window.location.search) return;

    let dir = 'vertical';
    if (link.dataset.navIndex != null && currentNavIndex >= 0) {
      const targetIdx = Number(link.dataset.navIndex);
      if (targetIdx > currentNavIndex) dir = 'forward';
      else if (targetIdx < currentNavIndex) dir = 'backward';
    }

    try {
      sessionStorage.setItem('aric-nav-dir', dir);
    } catch (e) {
      /* ignore */
    }
    root.dataset.navDir = dir;

    if (navList && navList.contains(link)) {
      navigatingLink = link;
      moveIndicator(link);
    }
    if (progressBar && !reducedMotion) {
      progressBar.classList.add('is-navigating');
    }

    if (supportsMpaViewTransitions || reducedMotion) {
      return;
    }

    event.preventDefault();
    try {
      sessionStorage.setItem('aric-nav-fallback', dir);
    } catch (e) {
      /* ignore */
    }
    root.classList.add('is-leaving');
    window.setTimeout(() => {
      window.location.href = url.href;
    }, 170);
  });

  if (!reducedMotion && 'IntersectionObserver' in window) {
    const targets = document.querySelectorAll(
      '.feature-block, .publication-entry, .region-card, .dataset-panel, .data-guide, .embed'
    );
    const thresholdY = window.innerHeight * 0.95;
    const pending = [];
    targets.forEach((el) => {
      if (el.getBoundingClientRect().top > thresholdY) {
        el.classList.add('reveal-pending');
        pending.push(el);
      }
    });

    if (pending.length) {
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.remove('reveal-pending');
              entry.target.classList.add('is-revealed');
              observer.unobserve(entry.target);
            }
          });
        },
        { rootMargin: '0px 0px -40px 0px', threshold: 0.05 }
      );
      pending.forEach((el) => observer.observe(el));
    }
  }
})();
