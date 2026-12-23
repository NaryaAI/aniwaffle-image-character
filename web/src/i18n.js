const T = {
  en: {
    name: 'Aniwaffle Mezame', short: 'Mezame', title: 'Wake up\na picture.', lead: 'Drop in a character. About ten seconds later they say hello, and you can talk to them.',
    nav_people: 'Characters', nav_how: 'How it works', nav_mine: 'Yours', other: '日本語', other_lang: 'ja',
    pick: 'Use your own picture', formats: 'Illustrations, game and 3D characters. No photos of real people.',
    
    
    picked: 'Nice to meet them!', rights: 'I made this picture or have the right to use it', keep: 'Google models read the picture and draw the expressions, which costs about $0.30 on your Gemini key. Everything is kept in the data folder on this computer until you delete it.',
    go: 'Bring them to life', again: 'Another picture', uploading: 'Uploading…', yours: 'Your characters', people: 'Pick someone and say hi', all: 'Show all {n}', people_p: 'Tap a picture and talk out loud, or type.', home: 'All characters',
    how: 'How it works', talk: 'Talk to {n}', hear: 'Hear them say hello', greeting: 'First hello', talking: 'On a call', faces: 'Expressions', mood_happy: 'Happy', mood_surprised: 'Surprised', mood_shy: 'Shy', mood_sad: 'Sad', to_people: 'Meet the others',
    who: 'WHO?', unknown: '???', unknown_p: 'They will tell you in a moment', drop: 'DROP', b1: 'What are you up to?', b2: 'Watching the rain. Want to join me?',
    s1: 'Drop in a picture', s1p: 'An illustration, a game character, a 3D render. One clear face is enough.', s2: 'They find their voice', s2p: 'They get a personality, a voice and a first hello. You can design another voice in your own words.', s3: 'Just talk', s3p: 'Speak or type in your language. Their face moves along with what they say.', s4: 'Make them yours', s4p: 'Everything runs on your computer with your own keys. Change voices, add characters, change the code.',
    rules: 'Drawn and rendered characters only, no photos of real people. Pictures, characters and keys stay on this computer; only what each service needs is sent to it.', voices_by: 'Voices by Aniwaffle', 
    looking: 'Looking at the picture…', meeting: 'Getting to know them. They will say hello in a moment…', queued: 'A few others are ahead of you…', choose: 'There are several people here. Tap the one you want to talk to.',
    drawing: 'You can start talking. Expressions are still being drawn, {a} of {b}', connecting: 'Connecting…', reconnecting: 'The connection dropped. Reconnecting…',
    listening: 'Just speak', hello_first: 'You can talk after their hello', muted: 'You are muted', mute: 'Mute', unmute: 'Unmute', hang: 'Hang up', send: 'Send', write: 'Or type something…', 
    voice: 'Voice', del: 'Delete', close: 'Close', use: 'Use this', using: 'In use', play: 'Play', stop: 'Stop',
    voices: 'Ready-made voices', design: 'Design a new voice', design_hint: 'Describe it in your own words: age, pitch, tone, personality…', design_go: 'Make three candidates', designing: 'Designing the voice, about 10 seconds…', candidate: 'Candidate {n}', saving: 'Switching to the new voice, about 10 seconds…', designed: 'Designed for them',
    make: 'Bring your own picture',
    del_t: 'Delete {n}?', del_p: 'The picture, expressions, character and designed voice are deleted right away.', del_go: 'Delete', cancel: 'Cancel',
    over_hung_up: 'The call has ended.', over_idle: 'It was quiet for a while, so the call ended.', over_lost: 'The call was disconnected.', again_call: 'Talk again',
    nomic: 'The microphone is blocked. Allow it in your browser settings, or type instead.', type_call: 'Type instead', nogl: 'This browser has no WebGL2, so the picture will not move. Talking still works.',
    e_photo: 'This looks like a photo of a real person. Only drawn or rendered characters are accepted.', e_likeness: 'This looks like a real public figure and cannot be used.', e_sexual: 'This picture contains nudity or sexual content and cannot be used.', e_violence: 'This picture is too graphic to use.', e_blocked: 'This picture cannot be used.',
    e_no_face: 'No clearly visible face was found. Try a picture with a larger, clearer face.', e_bad_image: 'This file cannot be opened. Use PNG, JPG or WebP.', e_bad_size: 'The picture is too small or too long. The short side needs at least 200 pixels.', e_too_big: 'The picture is larger than {m} MB.', e_rights: 'Please confirm that you may use this picture.',
    e_failed: 'That did not work. The terminal window says more.', retry: 'Try again',
    
    e_voice_refused: 'This description cannot be used. No voices of real people, and no children’s voices.', e_not_found: 'This character was not found. It may have been deleted.', e_network: 'Could not connect. Check your network and try again.', e_connect: 'The call did not connect. Please try again.', e_mic: 'The microphone is blocked.',
    settings: 'Settings', set_keys: 'Set up your keys', need_keys: 'Characters can say hello right away. To talk with them, add your own keys once.', need_gemini: 'Bringing your own picture needs a Gemini key. The characters below work without one.', keys_title: 'Bring your\nown keys.', keys_p: 'Mezame runs on your computer and uses your accounts. Two keys are enough to start typing, a third one lets them hear you.', for_aniwaffle: 'Voice', for_openai: 'Words', for_deepgram: 'Ears', for_gemini: 'Your own pictures', why_aniwaffle: 'Speaks for the characters and designs new voices.', why_openai: 'Thinks of what they say.', why_deepgram: 'Turns what you say into text. Without it you can still type.', why_gemini: 'Looks at a picture you add and draws its expressions, about $0.30 per character. The ready-made characters do not need it.', get_key: 'Get a key', key_paste: 'Paste the key', key_change: 'Paste a new key to replace it', key_set: 'Set (…{e})', key_none: 'Not set', key_later: 'Not set, optional', key_refused: '{s} did not accept this key.', key_model: 'The key works, but it cannot use the OpenAI model chosen in .env.', key_unreachable: '{s} did not answer. Check your network and save again.', save: 'Check and save', trying: 'Trying the keys…', saved: 'Saved. All of them work.', save_none: 'Paste at least one key.', start_talking: 'Start talking', keys_stay: 'The keys are written to the .env file in the app folder on this computer. They are only sent to the service they belong to.', nodeepgram: 'They cannot hear you yet: the Deepgram key is missing. You can type instead.', over_mic: 'The microphone stopped working.', over_service: '{s} stopped answering. Check the key and the credit left on that account.', e_starting: 'The app is still starting. Try again in a few seconds.', e_aniwaffle: 'Aniwaffle did not answer. Check the key in the settings and try again.', e_aniwaffle_limit: 'Your Aniwaffle account has no credits left or is asked too often. Try again in a minute.', e_key: 'The {s} key is missing. You can add it in the settings.', e_openai: 'OpenAI did not answer. Check the key and the credit left on that account.', e_gemini: 'Gemini did not answer. Try again.', voices_all: 'All other voices you can use ({n})', saving_short: 'Switching voices…',
    // The public website says these differently: there the app does not run on the visitor's computer.
    keep_site: 'Google models read the picture and draw the expressions, which costs about $0.30 on your Gemini key. Only you can see this character. Everything is deleted after 7 days, or whenever you like.',
    s4p_site: 'Your characters stay here for 7 days. To keep them for good, run the app on your own computer. The code is open.',
    rules_site: 'Drawn and rendered characters only, no photos of real people. We do not record calls. Your keys stay in your browser, and your pictures are deleted after 7 days.',
    keys_p_site: 'This site is free and runs on your own accounts with the services below. Two keys are enough to start typing, a third one lets them hear you.',
    keys_stay_site: 'Your keys are encrypted and kept in this browser for 30 days. We do not store them. They pass through our server while you talk or make something, and each one only goes to the service it belongs to. Best use separate keys with a low spending limit.',
    key_model_site: 'The key works, but it cannot use the OpenAI model this site needs.', e_failed_site: 'That did not work. Please try again.',
    e_starting_site: 'The site is just starting. Try again in a few seconds.',
    forget: 'Remove my keys', forgotten: 'Removed from this browser.', run_it: 'Run it on your own computer', source: 'Source code', over_time: 'That was the longest a call can be here. You can call again right away.',
    e_today: 'Everyone together has used up today\'s talking time on this site. Come back tomorrow, or run the app on your own computer.', e_busy: 'All lines are taken right now. Please try again in a few minutes.', e_limit: 'That was a lot in a short time. Please try again later.',
  },
  ja: {
    name: 'Aniwaffle Mezame', short: 'Mezame', title: '絵が、\n目を覚ます。', lead: 'キャラクターの絵を入れると、10秒ほどであいさつしてくれます。そのまま声で話せます。',
    nav_people: 'キャラクター', nav_how: '使い方', nav_mine: 'あなたの', other: 'English', other_lang: 'en',
    pick: '自分の絵で話す', formats: 'イラスト、ゲームや3Dのキャラクターに対応。実在の人の写真は使えません。',
    
    
    picked: 'すてきな子！', rights: '自分で描いた絵、または使う権利のある絵です', keep: '絵の認識と表情の作画には Google のモデルを使います。1人あたり約0.3ドルが、あなたの Gemini の鍵にかかります。できたものはこのパソコンの data フォルダに保存され、いつでも削除できます。',
    go: '話せるようにする', again: '別の絵にする', uploading: 'アップロード中…', yours: 'あなたのキャラクター', people: '気になる子に、話しかけよう', all: '{n}人ぜんぶ見る', people_p: '絵をタップして、声で話すだけ。文字でも話せます。', home: 'みんなのところへ',
    how: '使い方', talk: '{n}と話す', hear: 'あいさつを聞く', greeting: 'はじめのあいさつ', talking: '通話中', faces: '表情', mood_happy: 'うれしい', mood_surprised: 'びっくり', mood_shy: 'てれ', mood_sad: 'かなしい', to_people: 'ほかの子に会う',
    who: 'だれ？', unknown: '？？？', unknown_p: 'もうすぐ名前がわかります', drop: 'ここに', b1: 'いま、なにしてるの？', b2: '雨をながめてたの。いっしょにどう？',
    s1: '絵を入れる', s1p: 'イラスト、ゲームのキャラクター、3D。顔がはっきり見えれば一枚で大丈夫。', s2: '声が生まれる', s2p: '性格と声が決まり、最初のあいさつをしてくれます。声は言葉で自由にデザインし直せます。', s3: 'そのまま話す', s3p: '声でも文字でも、いつもの言葉でどうぞ。話に合わせて表情も動きます。', s4: 'ずっと手元に', s4p: 'あなたのパソコンと、あなたの鍵で動きます。声を変えるのも、キャラクターを増やすのも自由です。',
    rules: '描かれた、または3Dで作られたキャラクターだけ使えます。実在の人の写真は使えません。絵もキャラクターも鍵もこのパソコンに保存され、各サービスには必要な分だけが送られます。', voices_by: '声：Aniwaffle', 
    looking: '絵を見ています…', meeting: 'もうすぐあいさつに来ます…', queued: '順番を待っています…', choose: '何人かいます。話したい相手をタップしてください。',
    drawing: 'もう話せます。表情を描いています {a}/{b}', connecting: '接続中…', reconnecting: '接続が切れました。再接続しています…',
    listening: 'そのまま話しかけてください', hello_first: 'あいさつのあとに話せます', muted: 'ミュート中です', mute: 'ミュート', unmute: 'ミュート解除', hang: '通話を終える', send: '送信', write: '文字でも話せます…', 
    voice: '声を変える', del: '削除', close: '閉じる', use: 'この声にする', using: '使用中', play: '試聴', stop: '停止',
    voices: 'おすすめの声', design: '新しい声をデザイン', design_hint: '年齢の感じ、高さ、話し方、性格などを自由に書いてください', design_go: '候補を3つ作る', designing: '声をデザインしています。約10秒…', candidate: '候補{n}', saving: '新しい声に切り替えています。約10秒…', designed: 'この子のための声',
    make: '自分の絵で作る',
    del_t: '{n}を削除しますか？', del_p: '絵、表情、キャラクター、デザインした声はすぐに削除されます。', del_go: '削除する', cancel: 'キャンセル',
    over_hung_up: '通話が終わりました。', over_idle: 'しばらく会話がなかったので通話を終えました。', over_lost: '通話が切れました。', again_call: 'もう一度話す',
    nomic: 'マイクが使えません。ブラウザの設定で許可するか、文字で話してください。', type_call: '文字で話す', nogl: 'このブラウザは WebGL2 に対応していないため絵は動きませんが、会話はできます。',
    e_photo: '実在の人の写真のようです。描かれた、または3Dで作られたキャラクターだけ使えます。', e_likeness: '実在の著名人に見えるため使えません。', e_sexual: '裸や性的な内容が含まれているため使えません。', e_violence: '残酷な表現が含まれているため使えません。', e_blocked: 'この絵は使えません。',
    e_no_face: 'はっきり見える顔が見つかりませんでした。顔が大きく写った絵で試してください。', e_bad_image: 'このファイルは開けません。PNG、JPG、WebP を使ってください。', e_bad_size: '絵が小さすぎるか、細長すぎます。短い辺は200ピクセル以上必要です。', e_too_big: '絵が {m} MB を超えています。', e_rights: 'この絵を使う権利があることを確認してください。',
    e_failed: 'うまくいきませんでした。くわしくはターミナルの表示を見てください。', retry: 'もう一度試す',
    
    e_voice_refused: 'この説明は使えません。実在の人や子どもの声は作れません。', e_not_found: 'キャラクターが見つかりません。削除された可能性があります。', e_network: '接続できません。ネットワークを確認してください。', e_connect: 'つながりませんでした。もう一度お試しください。', e_mic: 'マイクが使えません。',
    settings: '設定', set_keys: '鍵を設定する', need_keys: 'あいさつは今すぐ聞けます。会話するには、最初に一度だけ自分の鍵を設定してください。', need_gemini: '自分の絵を使うには Gemini の鍵が必要です。下のキャラクターとは、なくても話せます。', keys_title: 'あなたの鍵で、\n動きます。', keys_p: 'Mezame はあなたのパソコンで動き、あなたのアカウントを使います。鍵が2つあれば文字で、3つあれば声で話せます。', for_aniwaffle: '声', for_openai: 'ことば', for_deepgram: '耳', for_gemini: '自分の絵', why_aniwaffle: 'キャラクターの声になります。新しい声のデザインにも使います。', why_openai: 'キャラクターの返事を考えます。', why_deepgram: 'あなたの声を文字にします。なくても文字で話せます。', why_gemini: '追加した絵を見て、表情を描きます。1人あたり約0.3ドル。用意されたキャラクターだけなら、なくても大丈夫です。', get_key: '鍵を取得する', key_paste: '鍵を貼り付け', key_change: '変えるときは新しい鍵を貼り付け', key_set: '設定済み …{e}', key_none: '未設定', key_later: '未設定（なくてもOK）', key_refused: 'この鍵は {s} で使えませんでした。', key_model: '鍵は使えますが、.env で選んだ OpenAI のモデルを利用できません。', key_unreachable: '{s} につながりません。ネットワークを確認して、もう一度保存してください。', save: '確認して保存', trying: '鍵を試しています…', saved: '保存しました。すべて使えます。', save_none: '鍵を1つ以上貼り付けてください。', start_talking: '話しに行く', keys_stay: '鍵はこのパソコンの、アプリのフォルダにある .env ファイルに保存されます。それぞれのサービス以外には送られません。', nodeepgram: 'Deepgram の鍵がないため、まだ声が聞こえません。文字でなら話せます。', over_mic: 'マイクが使えなくなりました。', over_service: '{s} から返事がありません。鍵と、アカウントの残高を確認してください。', e_starting: 'まだ起動中です。数秒後にもう一度お試しください。', e_aniwaffle: 'Aniwaffle から返事がありません。設定で鍵を確認して、もう一度お試しください。', e_aniwaffle_limit: 'Aniwaffle の残高がないか、回数の上限に達しました。1分後にもう一度お試しください。', e_key: '{s} の鍵がありません。設定で追加できます。', e_openai: 'OpenAI から返事がありません。鍵と、アカウントの残高を確認してください。', e_gemini: 'Gemini から返事がありません。もう一度お試しください。', voices_all: '使えるほかの声（{n}）', saving_short: '声を切り替えています…',
    keep_site: '絵の認識と表情の作画には Google のモデルを使います。1人あたり約0.3ドルが、あなたの Gemini の鍵にかかります。このキャラクターが見えるのはあなただけです。7日後に自動で削除され、いつでも自分で削除できます。',
    s4_site: '自分だけの子に', s4p_site: '作ったキャラクターは7日間ここにいます。ずっと残したいときは、公開しているコードをあなたのパソコンで動かせます。',
    rules_site: '描かれた、または3Dで作られたキャラクターだけ使えます。実在の人の写真は使えません。通話は録音しません。鍵はあなたのブラウザに保存され、絵は7日後に削除されます。',
    keys_p_site: 'このサイトは無料です。下の各サービスは、あなたのアカウントで動きます。鍵が2つあれば文字で、3つあれば声で話せます。',
    keys_stay_site: '鍵は暗号化して、このブラウザに30日間だけ保存します。このサイトには保存しません。会話や作成のあいだだけサーバーを通り、それぞれのサービスにだけ送られます。利用額の上限を低くした専用の鍵がおすすめです。',
    key_model_site: '鍵は使えますが、このサイトに必要な OpenAI のモデルを利用できません。', e_failed_site: 'うまくいきませんでした。もう一度お試しください。',
    e_starting_site: 'サイトを起動しています。数秒後にもう一度お試しください。',
    forget: '鍵を消す', forgotten: 'このブラウザから消しました。', run_it: '自分のパソコンで動かす', source: 'ソースコード', over_time: '1回の通話時間の上限になりました。すぐにまた話せます。',
    e_today: '今日このサイトで話せる時間は終わりました。明日また来るか、自分のパソコンで動かしてください。', e_busy: 'いま満員です。数分後にもう一度お試しください。', e_limit: '短い時間に何度も使われました。しばらくしてからお試しください。',
  },
};
let kept; try { kept = localStorage.lang; } catch { /* private mode */ }
// Japanese unless the link or the visitor asks for English. The browser's own language does not count: Japanese is what the characters do best.
export const lang = (new URLSearchParams(location.search).get('lang') ?? kept) === 'en' ? 'en' : 'ja';
export const speak = to => { try { localStorage.lang = to; } catch { /* private mode */ } const u = new URL(location); u.searchParams.delete('lang'); location.replace(u); };
document.documentElement.lang = lang;
export const SITE = 'site' in document.documentElement.dataset;      // the public website, not somebody's own computer
const word = k => T[lang][k] ?? T.en[k];
export const t = (k, v = {}) => ((SITE ? word(k + '_site') : null) ?? word(k) ?? k).replace(/\{(\w)\}/g, (_, n) => v[n] ?? '');
export const SERVICE = { aniwaffle: 'Aniwaffle', openai: 'OpenAI', deepgram: 'Deepgram', gemini: 'Gemini' };
export const problem = (code = '', v) => code.startsWith('key_') ? t('e_key', { s: SERVICE[code.slice(4)] }) : t(T.en['e_' + code] ? 'e_' + code : 'e_failed', v);
