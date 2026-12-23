# Mezame

[English](README.md)

キャラクターの絵を一枚入れると、約30秒で目を覚まし、声や文字で話せるようになります。名前と性格と声が決まり、話すあいだ表情も動きます。

![あいさつする狐耳の神社の守り人。ことばに合わせて口と目と表情が動きます](docs/hello-ja.webp)

**[mezame.aniwaffle.com](https://mezame.aniwaffle.com/) ですぐに試せます。** 下の手順で、自分のパソコンでも動かせます。どちらも自分の鍵を使います。すぐに話せるキャラクターが26人入っていて（日本語と英語）、あいさつは鍵がなくても聞けます。

![トップページ。ポスターと、自分の絵を入れるボタン](docs/home-ja.webp)

## はじめかた

**Docker を使う場合**（Linux、macOS、Windows）

```sh
git clone https://github.com/NaryaAI/aniwaffle-mezame
cd aniwaffle-mezame
docker compose up --build
```

**Docker を使わない場合**（Linux、macOS、WSL）。Python 3.12 以上と Node.js 20 以上が必要です。Mac では `brew install livekit` も実行してください。

```sh
git clone https://github.com/NaryaAI/aniwaffle-mezame
cd aniwaffle-mezame
./run.sh
```

**http://localhost:8790** を開き、「設定」で鍵を入れてください。鍵は保存前に確認され、使えるものだけが保存されます。ファイルで設定したい場合は、`.env.example` を `.env` にコピーして書き込んでください。

## 鍵

| 鍵 | 役割 | 必要なとき |
| --- | --- | --- |
| [Aniwaffle](https://aniwaffle.com/app/keys) | キャラクターの声、新しい声のデザイン | 会話 |
| [OpenAI](https://platform.openai.com/api-keys) | 返事を考える | 会話 |
| [Deepgram](https://console.deepgram.com/) | あなたの声を文字にする | 声での会話（なくても文字で話せます） |
| [Gemini](https://aistudio.google.com/apikey) | 追加した絵を見て、表情を描く | 自分の絵（1人あたり約0.3ドル） |

鍵がなくても、キャラクターを見たり、あいさつを聞いたりできます。料金は各サービスから直接請求されます。

鍵はこのフォルダの `.env` に保存され（Docker ではボリュームの中）、読めるのはあなただけです。それぞれのサービス以外には送られません。Git の対象にもなりません。

## 困ったとき

- **「Port … is in use」と出る**：すでに起動しているか、ほかのアプリがポートを使っています。`PORT` と `LIVEKIT_PORT` で別の番号を指定してください。
- **Mac や Windows の Docker で、Firefox だけつながらない**：ほかのブラウザを使うか、Docker を使わずに起動してください。
- **マイクが使えない**：`http://localhost:8790` で開いてください。ブラウザは localhost か HTTPS でしかマイクを許可しません。
- **そのままでは、1台のパソコンで1人が使うためのアプリです。** ログイン機能はありません。インターネットに公開するときは、下のウェブサイトモードを使ってください。

## ウェブサイトとして公開する

同じアプリを、訪問者がそれぞれ自分の鍵を使う公開サイトとしても動かせます。`SITE_HOST`（ドメイン）、`SECRET_KEY`（長いランダムな文字列）、そしてブラウザから届く LiveKit サーバーの `LIVEKIT_URL`、`LIVEKIT_API_KEY`、`LIVEKIT_API_SECRET` を設定してください。

訪問者の鍵は暗号化され、その人のブラウザの Cookie にだけ保存されます。サーバーには保存しません。作ったキャラクターは本人にしか見えず、7日後に消えます。通話は1回5分までです（変更できます）。詳しくは [English README](README.md#as-a-website-for-other-people) をご覧ください。

## 絵のルール

描かれた、または3Dで作られたキャラクターだけ使えます。実在の人の写真、著名人に似せた絵、裸や残酷な表現は使えません。自分で描いた絵、または使う権利のある絵を使ってください。

しくみ、細かい設定、テストについては [English README](README.md) をご覧ください。

## 不具合やアイデア

[Issue](https://github.com/NaryaAI/aniwaffle-mezame/issues) でお知らせください。安全にかかわる問題は、公開の Issue ではなく[非公開の報告](https://github.com/NaryaAI/aniwaffle-mezame/security/advisories/new)をお使いください。鍵は書き込まないでください。

## ライセンス

コードと `seed/` のキャラクターは [MIT ライセンス](LICENSE)です。LiveKit、切り抜きモデル、フォント、各サービスで作られたものには、それぞれのライセンスや規約が適用されます。
