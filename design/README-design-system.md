SamurAI le habla al seller de Mercado Libre de igual a igual: le muestra cuánto le queda, qué hacer y lo hace. La marca es noche, índigo y un tajo; el producto aparece siempre como una ventana blanca encendida sobre ese fondo.

## Cómo escribir

- **Voseo siempre**: "Vendés mucho y no sabés cuánto te queda." Nunca "tú" ni "usted".
- **Frase corta, problema primero.** Decí lo que le pasa al seller y después lo que cambia: "Te enterás a fin de mes de que algo vendía a pérdida" → "Te avisamos el día que una publicación empieza a perder plata."
- **Plata, no métricas.** "Plata" y "cuánto te queda" antes que "optimización" o "insights".
- **Números concretos**: "60 envíos mal cobrados", "$ 450.000 en un mes". Sin dato real, no se publica.
- **Formato**: `$ 38.200`, `−$ 2.080` (signo menos, no guion), `USD 500`, `$ 2,1 M/mes`.
- **Mayúscula solo al inicio** en títulos y botones. Los rótulos `eyebrow` van en mayúscula sostenida.
- **Sin emojis y sin signos de exclamación.**
- Los módulos se nombran "Samu Analytics", "Samu Boost", "Samu Chat", "Samu Ops" y "Samu Rival". La marca se escribe **SamurAI**.
- La acción principal es siempre "Agendar una demo".

## Color

- Arrancá en `bg`. Subí un nivel con `surface-card`; usá `surface-sunken` para lo apagado.
- Títulos en `white`, párrafos en `text-body`, detalle en `text-muted`.
- `meli` está reservado: solo pinta las palabras "Mercado Libre", "MeLi" y "sellers".
- `brand` es del símbolo y de los acentos sobre blanco. No lo uses para texto sobre `bg`.
- El botón principal es blanco, no índigo.
- Cada módulo tiene su color `mod-*` y no se presta: Analytics verde, Boost amarillo, Chat violeta, Ops celeste, Rival naranja.
- Dentro de una ventana cambiá de familia: texto `window-ink`, estados con `*-ink` sobre `*-soft`. Los tonos claros de la noche no se leen sobre blanco.

## Tipografía

- Manrope (`display`) para titulares, cifras y nombres de módulo, en 600 y con interletrado negativo; las cifras van en 500 y el lema en 700.
- Inter (`sans`) para todo lo demás: 400 para leer, 600 para actuar.
- `display` una vez por página, `title` por sección, `heading` en tarjetas. No bajes de 12px.

## Fondo y luz

- El hero y el cierre usan `AuraSection`: luces `aura-*` en los bordes y grilla de 68px. El centro queda limpio para el texto.
- Las luces `glow-*` viven solo en el media de `FeatureRow`, una combinación por fila.
- El degradé `plan-start` → `plan-mid` → `plan-end` es exclusivo de `PlanBanner`.
- Las tarjetas se separan por tono y un borde `border`. Solo `AlertCard` y `ExampleCard` llevan `shadow-float`.

## Layout y forma

- Contenido centrado de `container`. Títulos de sección centrados; el FAQ y el cierre van en dos columnas.
- `space-24` o más entre secciones, `space-4` entre tarjetas, `space-6` adentro.
- Radios por tamaño: `radius-md` en controles, `radius-lg` en ventanas, `radius-xl` en tarjetas grandes, `radius-full` en píldoras.
- El punteado significa opcional ("Lo sumás si lo necesitás").

## Interacción

- Foco: 2px sólidos separados 2px. `focus` sobre la noche, `brand` sobre `window`, `white` sobre el degradé.
- Hover por cambio de fondo o borde en 150ms. Nada se mueve ni se agranda.
- Ningún estado depende solo del color: sumá palabra, signo o ícono.

## Iconografía

Lucide, trazo 2 y puntas redondeadas, siempre junto a un texto. Cada herramienta tiene un ícono fijo; la lista está en `assets/Iconos/README.md`. En tarjetas de módulo va dentro de un cuadradito con `radius-sm`, en el color del módulo.

## Logo

Usá `samurai-logo-fondo-oscuro.png` sobre la noche, `samurai-logo-fondo-claro.png` sobre blanco y `samurai-simbolo.png` cuando el nombre ya está cerca. El símbolo siempre va en `brand`.
