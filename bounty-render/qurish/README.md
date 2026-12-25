# 3D shahar
`web/shahar.js` shu yerdagi `shahar.src.js` dan yig'iladi. Saytni ishlatish uchun kerak emas, faqat sahnani o'zgartirsangiz:

    npm i three@0.170 esbuild
    npx esbuild shahar.src.js --bundle --minify --format=iife --target=es2020 --legal-comments=eof --outfile=../web/shahar.js
