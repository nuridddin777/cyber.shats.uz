const HR=36e5, NOW=Date.now();
const TYPES={bb:['Bug bounty',"Tasdiqlangan zaiflik uçun mukofot"],vdp:['VDP',"Mukofotsiz xabar qabul qiliş kanali"],pt:['Pentest',"Belgilangan muddatli tekşiruv"],sp:['Sprint',"Tor scope, qisqa muddat, yuqori mukofot"]};
const PROGS=[
{id:'dokon',own:1,n:'Bozor Online',k:'Savdo',ty:'bb',w:"Internet-dökon, savat va tölov oqimi",in:['dokon.bozor.example','*.api.bozor.example'],out:['blog.bozor.example'],r:[200000,600000,2000000,5000000],f:"IDOR, narx mantiği, tölov holatini soxtalaştiriş",budget:30000000},
{id:'pay',own:1,priv:1,n:'Bozor Pay',k:'Moliya',ty:'bb',w:"Tölov ilovasining sinov muhiti",in:['sandbox.pay.example','api.pay.example'],out:['pay.example'],r:[500000,1500000,6000000,18000000],f:"Autentifikatsiya, limitlar, parallel sörovlar",budget:60000000},
{id:'salomat',n:'Salomat Klinika',k:"Soğliq",ty:'bb',w:'Bemor kabineti va navbat oliş tizimi',in:['kabinet.salomat.example'],out:['mail.salomat.example'],r:[300000,900000,3000000,8000000],f:"Bemor yozuvlariga ruxsatsiz kiriş, faqat sinov akkauntlari bilan",budget:25000000},
{id:'yetkaz',n:'Tez Yetkaz',k:'Logistika',ty:'sp',w:'Yangi kuzatuv xizmati, reliz oldidan 14 kun',in:['kuzatuv.yetkaz.example','api.yetkaz.example'],out:['eski.yetkaz.example'],r:[250000,800000,3500000,9000000],f:"Manzil ma'lumotlari sizişi, buyurtma holatini almaştiriş",budget:20000000},
{id:'ziyo',n:'Ziyo Akademiya',k:"Ta'lim",ty:'bb',w:'Onlayn kurslar, testlar va sertifikatlar',in:['*.ziyo.example'],out:['video.ziyo.example'],r:[100000,400000,1200000,3000000],f:"Baholarni özgartiriş, yopiq kurslarga kiriş, saqlangan XSS",budget:10000000},
{id:'hudud',n:'Hudud Portali',k:'Davlat xizmati',ty:'vdp',w:'Fuqarolar murojaati portali',in:['portal.hudud.example'],out:['ichki.hudud.example'],r:[0,0,0,0],f:"Şaxsiy ma'lumot sizişi, autentifikatsiya xatolari",budget:0},
{id:'bulut',n:'Bulut Xost',k:'IT',ty:'pt',priv:1,w:'Mijozlar paneli va hisob-kitob API si',in:['panel.bulut.example','billing.bulut.example'],out:['status.bulut.example'],r:[400000,1200000,4000000,12000000],f:"Mijozlar orasidagi ajratiş, huquqni oşiriş",budget:40000000}];
const VT={ // zaiflik turi: [kalit so'zlar, boshlang'ich CVSS]
"Ruxsat nazorati (IDOR)":[['idor','boşqa foydalanuvçi','boşqa mijoz','begona','egalik','raqamini almaştir',"id ni özgart"],'NLLNUHNN'],
"SQL injection":[['sql','union','inyeksiya','injection'],'NLNNUHHH'],
"XSS":[['xss','skript','script','onerror','alert('],'NLNRCLLN'],
"SSRF":[['ssrf','içki tarmoq','169.254','localhost','metadata'],'NLLNCHNN'],
"Autentifikatsiya":[['jwt','token','parol','sessiya','2fa','otp','login','kiriş kodi'],'NLNNUHHN'],
"Biznes mantiq":[['narx','manfiy','kupon','chegirma','limit','parallel','race'],'NLLNUNHN'],
"Ma'lumot sizishi":[['sizish','oshkor','backup','.git','.env','kalit'],'NLNNUHNN'],
"CSRF":[['csrf','soxta sörov'],'NLNRUNLN'],
"Boshqa":[[],'NLLNULNN']};
const mkv=s=>Object.fromEntries(['AV','AC','PR','UI','S','C','I','A'].map((k,i)=>[k,s[i]]));
const seedReports=()=>{let n=1040;const R=(p,by,type,title,asset,h,st,o={})=>({id:'SH-'+(++n),p,by,type,title,asset,t:NOW-h*HR,st,v:mkv(o.v||VT[type][1]),steps:o.s||"1. A akkaunt bilan kiring\n2. Sörovni uşlab, parametrni özgartiring\n3. Javobdagi ma'lumotni soliştiring",impact:o.i||"Hujumçi boşqa foydalanuvçi ma'lumotini köradi yoki özgartiradi, bu mijozlar işonçi va şaxsiy ma'lumotlarga zarar yetkazadi.",rec:"Tekşiruvni server tomonda har bir sörovda bajariş",reward:o.r||0,paid:o.paid||0,log:[{t:NOW-h*HR,w:by,x:'Hisobot yuborildi',e:1},...(o.log||[]).map(l=>({t:NOW-l[0]*HR,w:l[1],x:l[2],e:l[3]??1}))]});
return [
R('dokon','lola.sec',"Ruxsat nazorati (IDOR)","Buyurtma API sida IDOR boşqa mijoz manzilini oçadi","v2.api.bozor.example/buyurtma/1042",20,'yangi',{s:"1. A akkaunt bilan buyurtma yarating\n2. GET /buyurtma/1042 sörovini B akkaunt sessiyasi bilan yuboring\n3. Javobda A ning manzili va telefoni qaytadi"}),
R('dokon','nodir_x',"Ruxsat nazorati (IDOR)","IDOR: buyurtma raqamini almaştirsa boşqa mijoz manzili çiqadi","v2.api.bozor.example/buyurtma/1050",5,'yangi',{s:"1. Öz buyurtmangizni oçing\n2. GET /buyurtma/1050 sörovida raqamni almaştiring\n3. Boşqa mijoz manzili va telefoni qaytadi"}),
R('salomat','siz',"Ruxsat nazorati (IDOR)","Tahlil natijasi havolasi boşqa bemorga ham oçiladi","kabinet.salomat.example/tahlil/88",70,'tasdiq',{r:2500000,log:[[62,'Triager','Ikki sinov akkaunti bilan takrorlandi. Tasdiqlandi.']]}),
R('dokon','bek0x',"Biznes mantiq","Kupon parallel sörovlar bilan bir neça marta işlaydi","dokon.bozor.example/savat/kupon",96,'tasdiq',{r:1900000,log:[[80,'Triager','Zaiflik tasdiqlandi, mukofot taklif qilindi.']]}),
R('dokon','siz',"XSS","Mahsulot şarhidagi saqlangan XSS admin panelida işlaydi","dokon.bozor.example/sharh",240,'yopildi',{v:'NLLRCHLN',r:1800000,paid:1800000,log:[[230,'Triager','Tasdiqlandi.'],[200,'Bozor Online',"Mukofot tölandi"],[150,'Bozor Online','Tuzatildi, qayta tekşiriş söraldi'],[140,'siz','Tuzatiş tasdiqlandi']]}),
R('ziyo','lola.sec',"Autentifikatsiya","Parolni tiklaş kodi çeklovsiz taxmin qilinadi","id.ziyo.example/tiklash",400,'yopildi',{r:2600000,paid:2600000}),
R('yetkaz','sardor.h',"Ma'lumot sizişi","Kuzatuv havolasi mijoz telefonini oçiq körsatadi","kuzatuv.yetkaz.example/k/71",30,'aniqlik',{log:[[22,'Triager',"Qaysi akkaunt bilan takrorlanganini va töliq sörovni yuboring."]]}),
R('pay','bek0x',"Biznes mantiq","Kunlik limit parallel sörovlar bilan oşib ketadi","api.pay.example/otkazma",52,'tuzatildi',{v:'NLLNUNHN',r:4200000,paid:4200000,log:[[44,'Triager','Tasdiqlandi.'],[20,'Bozor Pay',"Tuzatildi, qayta tekşiriş söraldi"]]}),
R('ziyo','nodir_x',"XSS","Kurs qidiruvida aks etgan XSS","app.ziyo.example/qidiruv",300,'dublikat',{log:[[290,'Triager','SH-1038 bilan bir xil.']]}),
R('hudud','lola.sec',"Ma'lumot sizişi","Murojaat fayllari röyxati autentifikatsiyasiz oçiladi","portal.hudud.example/fayllar",14,'yangi'),
R('salomat','bek0x',"SSRF","Rasm havolasi orqali içki tarmoqqa sörov","kabinet.salomat.example/avatar",9,'yangi')]};
