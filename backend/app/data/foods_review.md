# Food data to check

Made by `scripts/import_foods.py`. Nutrition per 100 g is copied from the source. A person should check the items below.

## Unit weights that don't come from the source

| Food | Unit | Grams |
|---|---|---|
| Rice (`rice`) | katori | 150 |
| Veg pulao (`veg-pulao`) | katori | 150 |
| Lemon rice (`lemon-rice`) | katori | 150 |
| Curd rice (`curd-rice`) | katori | 150 |
| Veg biryani (`veg-biryani`) | katori | 150 |
| Mutton biryani (`mutton-biryani`) | katori | 150 |
| Khichdi (`khichdi`) | katori | 150 |
| Poha (`poha`) | katori | 150 |
| Upma (`upma`) | katori | 150 |
| Cornflakes with milk (`cornflakes-milk`) | katori | 150 |
| White bread (`white-bread`) | piece | 30 |
| Brown bread (`brown-bread`) | piece | 30 |
| Oats (`oats`) | cup | 80 |
| Oats (`oats`) | tbsp | 10 |
| Dal (`dal`) | katori | 150 |
| Moong dal (`moong-dal`) | katori | 150 |
| Chana dal (`chana-dal`) | katori | 150 |
| Dal makhani (`dal-makhani`) | katori | 150 |
| Dalma (`dalma`) | katori | 150 |
| Sambar (`sambar`) | katori | 150 |
| Rajma (`rajma`) | katori | 150 |
| Chole (`chole`) | katori | 150 |
| Kala chana (`kala-chana`) | katori | 150 |
| Sprouts salad (`sprouts-salad`) | katori | 150 |
| Aloo matar (`aloo-matar`) | katori | 150 |
| Aloo gobi (`aloo-gobhi`) | katori | 150 |
| Aloo sabzi (`aloo-sabzi`) | katori | 150 |
| Aloo methi (`aloo-methi`) | katori | 150 |
| Matar sabzi (`matar-sabzi`) | katori | 150 |
| Bhindi sabzi (`bhindi`) | katori | 150 |
| Baingan bharta (`baingan-bharta`) | katori | 150 |
| Cabbage peas sabzi (`cabbage-peas`) | katori | 150 |
| Palak aloo (`palak-aloo`) | katori | 150 |
| Palak paneer (`palak-paneer`) | katori | 150 |
| Matar paneer (`matar-paneer`) | katori | 150 |
| Kadhai paneer (`kadhai-paneer`) | katori | 150 |
| Paneer tikka (`paneer-tikka`) | katori | 150 |
| Egg curry (`egg-curry`) | katori | 150 |
| Chicken curry (`chicken-curry`) | katori | 150 |
| Butter chicken (`butter-chicken`) | katori | 150 |
| Tandoori chicken (`tandoori-chicken`) | piece | 100 |
| Chicken pulao (`chicken-pulao`) | katori | 150 |
| Fish curry (`fish-curry`) | katori | 150 |
| Bengali fish curry (`bengali-fish-curry`) | katori | 150 |
| Mutton do pyaza (`mutton-curry`) | katori | 150 |
| Keema matar (`keema-matar`) | katori | 150 |
| Curd (dahi) (`curd`) | katori | 150 |
| Curd (dahi) (`curd`) | tbsp | 15 |
| Cucumber raita (`raita`) | katori | 150 |
| Fruit salad (`fruit-salad`) | katori | 150 |
| Banana (`banana`) | piece | 150 |
| Roasted peanuts (`peanuts`) | tbsp | 10 |
| Roasted peanuts (`peanuts`) | katori | 70 |
| Peanut butter (`peanut-butter`) | tbsp | 16 |
| Mixed nuts (`mixed-nuts`) | tbsp | 10 |
| Mixed nuts (`mixed-nuts`) | katori | 70 |
| Tea (chai) (`chai`) | cup | 150 |
| Coffee (`coffee`) | cup | 150 |
| Chaas (salted lassi) (`chaas`) | glass | 250 |
| Sweet lassi (`sweet-lassi`) | glass | 250 |
| Nimbu pani (`lemonade`) | glass | 250 |
| Banana shake (`banana-shake`) | glass | 250 |
| Ghee (`ghee`) | tsp | 5 |
| Ghee (`ghee`) | tbsp | 13 |
| Butter (`butter`) | tsp | 5 |
| Butter (`butter`) | tbsp | 14 |
| Honey (`honey`) | tsp | 7 |
| Honey (`honey`) | tbsp | 21 |
| Sugar (`sugar`) | tsp | 4 |

## Notes

- `egg` uses INDB's poached egg row (ASC058) for both boiled and poached eggs. INDB's boiled egg row (ASC056) gives 45 kcal per 100 g and 151 g per egg, which looks wrong.
- `banana` comes from CoFID's "weighed with skin" row, so its piece weight (150 g) must also include the skin.
- Plain milk is not in INDB, CoFID or USDA rows in the repository, so it is left out. Tea, coffee, lassi and shakes include milk.
- Fried snacks (samosa, pakora, poori) are left out: their INDB values per 100 g look too high (often 600+ kcal).
- `dal` uses the mixed dal recipe (ASC155) for generic dal, toor dal and masoor dal.
- `mutton-curry` uses mutton do piaza (ASC234) for generic mutton curry.
- Bengali and Hindi names need a check by a fluent speaker.
