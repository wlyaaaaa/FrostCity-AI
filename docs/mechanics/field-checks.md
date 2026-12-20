# 攻略里的数字，到 1.7.1 还准吗？

[手册目录](README.md) · Windows 1.7.1（700526）· [用自己的存档和游戏包复算](../../catalog/RUNTIME.zh-CN.md)

实测来自[同一座城的接力局](../../lab/relay-review.md)，起始档为 1.7.0，后六档为 1.7.1。网页日期指发表或修订时间。最后一问涉及[《激流》](https://store.steampowered.com/app/4124760/?l=schinese)剧情。

## 267 住所，住得下 22,006 人吗？

**这一局差 5,322 个床位。** [Game Vault](https://frostpunk-2.game-vault.net/wiki/Shelter)（2025 年 11 月）粗估每千人约需 10 住所，也提醒难度会影响需求。照这个数算，267 住所能住 26,700 人。

第 181 周，这座城[每千人需 16 住所](population.md)。各区和建筑分别换算床位，舍去小数再相加，只能住 16,684 人。按全城总量算 `267 ÷ 0.016` 再舍去小数，还会多算 3 人。

## 应急班次加 25%，日产 198 怎么只到 246？

[游民星空](https://www.gamersky.com/handbook/202409/1818895.shtml)区分了调低生产比例释放人手和开应急班次增产。[Prima Games](https://primagames.com/tips/how-to-activate-emergency-shifts-in-frostpunk-2)估计增产约 20%～25%。两篇都发表于 2024 年 9 月。

**第 191 周，满员食品区和区内温室各产 99。** 暂停时开启班次，区内合计日产从 198 到 246，全城从 396 到 444。分别算 `99 × 1.25`，各舍去小数得 123，正好是 246。合并后再舍去小数会得到 247。

**换成八成人手，开班后日产从 158 到 206。** 第 192 周暂停时，先开班再减员、先减员再开班都得到 206。若把两项比例相乘，区和温室各产 `99 × 0.8 × 1.25 = 99`，合计只有 198。把 25 个百分点加到人手比例上，每处 `99 × (0.8 + 0.25)` 舍去小数得 103，合计正好 206。四成人手时也吻合，日产从 78 到 128。这个例子里，减员后再开班的相对增幅能超过 25%。[查看八次读数和核算方法](../../catalog/RUNTIME.zh-CN.md#efficiency)。

## “多数犹豫”能按一半赞成算吗？

**只看派别描述，算不出赞成票。** [Game Vault 的议会条目](https://frostpunk-2.game-vault.net/wiki/Council)（2026 年 3 月）把犹豫票概括为两边机会相等。「付费必需品」表决后，存档里末日派 29 人的态度都是犹豫，赞成机会却全为 0，实际 29 票全反对。

[三场表决](../../lab/relay-review.md)里，存档中赞成机会为 0.5、能确认投向的 58 票，28 赞成、30 反对。这个比例接近一半，还不足以证明每个人都独立抽签。

## 六座研究所，研究速度就是 210% 吗？

[游民星空](https://www.gamersky.com/handbook/202409/1818895_2.shtml)（2024 年 9 月）说新增研究所带来的提速逐渐减少。[玩家逐座记录](https://www.reddit.com/r/Frostpunk/comments/1leitji/research_speed_of_research_institute_others/)（2025 年 6 月）里，六座时为 210%。[2026 年 6 月的更新](https://store.steampowered.com/news/app/1601580/view/681879414933295948)调整了多座研究所的加成。

**1.7.1 的[研究所曲线](council.md#加一座研究所能提前多久)输入 6 得约 230%，全城速度还受难度等因素影响。** 这局只测到一座。400 个岗位有 320 人时，研究所贡献 80%，经济难度「匮乏」减 30 个百分点，「义务教育」加 15，两座最低效率的教学医院各加 2，合计 69%。

## 自动供暖会把各区加热到温暖吗？

**自动分配的目标是宜居。** [2025 年 5 月测试版玩家](https://www.reddit.com/r/Frostpunk/comments/1kesy7y/my_opinion_on_the_major_content_beta_so_far/)观察到自动分热只追求宜居。1.7.1 的三套供热配置和游戏提示都指向宜居。[暖度余额](power.md)到 0 就宜居，到 40 才温暖。

接力局七份存档里，全城自动分配都关着，中心区仍单独保持自动，每次都分到了足够宜居的热。全城自动开启时，缺热的同优先级区域谁先分到，还不清楚。

## 两城之间修两条小径，运力就从 250 变 500 吗？

[一位玩家](https://www.reddit.com/r/Frostpunk/comments/1rum29t/how_do_i_increase_the_amount_of_resources_i_can/)（2026 年 3 月）在新伦敦与老无畏舰之间修好第二条小径，上限仍是 250。[另一条未注明版本的回帖](https://www.reddit.com/r/Frostpunk/comments/1ftu2ou/can_a_helpful_steward_tell_me_if_im_being_an/)提到，缆车线路里夹一段小径也会受限。

**1.7.1 的[基础运力](frostland.md#缆车运力和前哨产量)是小径 250、缆车 600。** 调货面板分别检查去程和回程。单条混合路线按小径估算。多条路线并存时，游戏如何选路、能否叠加还没实测。

## 「爬行空间」和「楼下人」的霜地团队要求怎么变了？

[11 bit studios 的 1.7.1 公告](https://store.steampowered.com/news/app/1601580/view/762960796751757895)（2026 年 12 月 18 日，[公告全文备份](https://steamdb.info/patchnotes/27505773/)）列了两处不同的改动。

- **「爬行空间」取消了霜地团队门槛。** 这版游戏包中，四个选项已读出的条件也都没列这项要求。
- **「楼下人」移除了一项错误的霜地团队修正。** 「攻击狞笑者」的门槛查的是 10 支警卫队。选项的效果里仍能查到霜地团队 −10。仅凭这条记录，不能断定点下后实际会少 10 队。

在 [Catalog](../../catalog/README.zh-CN.md) 目录用下面的查询对照两件事。按钮要求看 `requirements`，选中后的动作看 `actions`。

~~~powershell
node facts.mjs $facts choice DA_S3_ACT3_TheCrawlSpace_Lens --full --limit 4
node facts.mjs $facts choice 'DA_S3_ACT1_ThePeopleDownstairs_BigLens#2' --full
~~~
