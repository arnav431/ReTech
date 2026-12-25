const fs = require('node:fs');
const assets = {
  'swiper/swiper-bundle.min.js': 'swiper.min.js',
  'swiper/swiper-bundle.min.css': 'swiper.min.css',
  'swiper/LICENSE': 'swiper.LICENSE.txt',
  'lottie-web/build/player/lottie_light.min.js': 'lottie.min.js',
  'lottie-web/LICENSE.md': 'lottie.LICENSE.txt'
};
for (const [source, dest] of Object.entries(assets)) {
  fs.copyFileSync('node_modules/' + source, 'src/scripts/vendor/' + dest);
}
