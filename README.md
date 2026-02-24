# Restaurant POS Tizimi

Restoran uchun yozilgan to'liq savdo boshqaruv tizimi. Stol buyurtmalari, olib ketish, oshpaz paneli, ombor va hisobotlar — hammasi bir joyda. Backend Django, frontend React bilan yozilgan, REST va WebSocket orqali bog'langan.

---

## Nima qiladi

Tizim buyurtmaning butun yo'lini qamrab oladi — mijoz o'tirgandan chek chiqarilguncha.

Xodimlar tizimga kirib, o'z bo'limlariga kirish huquqiga ega bo'ladi. Ofitsiantlar stol buyurtmalarini boshqaradi, kassirlar saboy (olib ketish) buyurtmalarini oladi, oshpaz o'z panelidagi kelayotgan buyurtmalarni ko'radi, adminlar esa kodni teginmasdan menyu yangilash yoki hisobot olishi mumkin.

**Asosiy imkoniyatlar:**

- Stollarni boshqarish va jonli holat ko'rsatish (bo'sh / band)
- Stol va saboy buyurtmalari uchun alohida oqimlar
- WebSocket orqali barcha qurilmalarda real vaqtda yangilanish
- Oshpaz paneli — kelayotgan buyurtmalarni ko'rish
- Termal printer chek chiqarish (80mm, Xprinter XP-80T da sinovdan o'tgan)
- Stol buyurtmalarida 10% xizmat haqi avtomatik qo'shiladi
- Yakunlangan va bekor qilingan buyurtmalar tarixi, soat bo'yicha filter
- Ombor / ingredientlarni kuzatish
- Admin paneli: foydalanuvchilar, menyu, stollar, maosh, hisobotlar

---

## Texnologiyalar

**Backend**
- Django + Django REST Framework
- Django Channels (WebSocket, Daphne orqali)
- JWT autentifikatsiya (SimpleJWT)
- SQLite (boshqa bazaga o'tkazish mumkin)

**Frontend**
- React 18 + TypeScript
- Vite
- Tailwind CSS
- React Router v6
- Axios
- Recharts (dashboard grafiklari)
- Lucide React (ikonkalar)

**Infratuzilma**
- Daphne ASGI server (produksiyada runserver o'rniga)
- NSSM — Daphne ni Windows service sifatida ishlatish uchun
- InMemoryChannelLayer (bitta process; ko'p worker kerak bo'lsa Redis ga o'tish kerak)

---

## Papka strukturasi

```
pos_system/                  # Django loyiha
├── cafe_pos/
│   ├── settings.py
│   ├── asgi.py              # Daphne kirish nuqtasi
│   └── urls.py
├── pos_system/
│   ├── models.py
│   ├── views.py
│   ├── serializers.py
│   ├── consumers.py         # WebSocket consumer
│   ├── routing.py
│   └── middleware.py        # WebSocket uchun JWT middleware
└── manage.py

pos-frontend/                # React ilova
├── src/
│   ├── pages/
│   │   ├── DashboardPage.tsx
│   │   ├── TablesPage.tsx
│   │   ├── TableOrderPage.tsx
│   │   ├── OrdersPage.tsx
│   │   ├── SaboyPage.tsx
│   │   ├── MenuPage.tsx
│   │   ├── CompletedPage.tsx
│   │   ├── WarehousePage.tsx
│   │   └── ChefPage.tsx
│   ├── components/
│   │   ├── OrderModal.tsx
│   │   ├── MenuSelector.tsx
│   │   ├── OrderCard.tsx
│   │   ├── PrintReceipt.tsx
│   │   └── Layout.tsx
│   ├── context/
│   │   ├── AuthContext.tsx
│   │   └── WebSocketContext.tsx   # Global WS ulanish
│   └── api/                       # Axios so'rovlari
└── package.json
```

---

## Ishga tushirish

### Backend

```bash
cd pos_system
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
```

Daphne bilan ishga tushirish (WebSocket uchun shart):

```bash
python -m daphne -b 0.0.0.0 -p 8000 cafe_pos.asgi:application
```

> **Eslatma:** Produksiyada `runserver` ishlatmang — WebSocket bir nechta ulanishda ishonchli ishlamaydi.

### Frontend

```bash
cd pos-frontend
npm install
npm run dev          
npm run build        
```

Build qilib bo'lgach `dist/` papkasini Django static files ga ko'chiring, shunda ikkalasi bir xil manzildan ishlaydi.

---

## WebSocket haqida

Frontend har bir brauzer tabida bitta doimiy WebSocket ulanishini saqlaydi — bu `WebSocketContext.tsx` da boshqariladi. Sahifalar o'zgarganda ulanish uzilmaydi, chunki barcha sahifalar bitta umumiy ulanishga obuna bo'ladi.

Backend `order_created`, `order_updated`, `order_closed` kabi eventlarni `pos_room` channel group orqali barcha ulangan qurilmalarga yuboradi.


---


## Foydalanuvchi rollari

| Rol | Kirish huquqi |
|-----|---------------|
| `super_admin` | Hamma narsa |
| `cashier` | Buyurtmalar, saboy, yakunlangan, menyu (faqat ko'rish) |
| `waiter` | Stollar, buyurtmalar, saboy |
| `chef` | Faqat oshpaz paneli (faqat ko'rish) |

---

## Chek chiqarish

Cheklar brauzer tomonida 80mm termal qog'oz formatida oddiy matn sifatida shakllantiriladi. Xprinter XP-80T da sinovdan o'tgan. Print `window.print()` to'g'ridan tugma bosish eventida chaqiriladi — brauzerning gesture cheklovlaridan qochish uchun async orqali chaqirilmaydi.

Chekda: buyurtma raqami, sana/vaqt, stol raqami yoki saboy belgisi, mahsulotlar ro'yxati, jami summa, 10% xizmat haqi (faqat stol buyurtmalarida) va umumiy to'lov ko'rsatiladi.

---

## Zaxira nusxa (Windows)


30 kunlik nusxa saqlanadi. Har kuni soat 03:00 da ishga tushadi, foydalanuvchi tizimga kirmagan bo'lsa ham ishlaydi.

---



## Litsenziya

Shaxsiy / ichki foydalanish uchun. Qayta tarqatish taqiqlangan.