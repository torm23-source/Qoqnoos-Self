# رفع موقت برای beeg.com: سایت دیگر لینک ویدیو را در facts/file نمی‌دهد
# و پخش‌کننده‌ی خودش آن را از video/play_url می‌گیرد.
# وقتی yt-dlp خودش اصلاح شد، این فایل را پاک کن.
from yt_dlp.extractor.beeg import BeegIE
from yt_dlp.utils import int_or_none, traverse_obj, unified_timestamp


class BeegPlayUrlIE(BeegIE, plugin_name='playurl'):
    def _real_extract(self, url):
        video_id = self._match_id(url)
        video = self._download_json(f'https://store.externulls.com/facts/file/{video_id}', video_id)
        # شناسه‌ی API صفرِ ابتدای لینک را ندارد
        play_path = self._download_webpage(
            f'https://store.externulls.com/video/play_url/{int(video_id)}', video_id).strip()
        return {
            'id': video_id,
            'title': traverse_obj(video, ('file', 'data', lambda _, v: v['cd_column'] == 'sf_name', 'cd_value'),
                                  get_all=False) or video_id,
            'duration': int_or_none(traverse_obj(video, ('file', 'fl_duration'))),
            'timestamp': unified_timestamp(traverse_obj(video, ('fc_facts', 0, 'fc_created'))),
            'formats': self._extract_m3u8_formats(
                f'https://video.beeg.com/{play_path}', video_id, ext='mp4', m3u8_id='hls'),
            'age_limit': 18,
        }
