// Same-origin bootstrap. A technical deep link never speculates on hero media.
if (!location.hash || location.hash === '#home') {
  const preload = document.createElement('link')
  preload.rel = 'preload'
  preload.as = 'image'
  preload.href = new URL(
    'media/showreel' + (matchMedia('(max-width: 700px)').matches ? '-mobile' : '') + '.webp',
    document.currentScript.src,
  ).href
  document.head.appendChild(preload)
}
