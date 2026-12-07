using Microsoft.AspNetCore.SignalR;

namespace TranslatorApi.Services;

/// <summary>Hub realtime. Server → client:
/// Pipeline A: "state", "event" (src/draft/final/metrics), "settings";
/// Pipeline B: "imageState", "screen" (chữ trên màn hình vừa đổi), "screenStats";
/// Pipeline C: "videoState", "video", "cue", "videoDeleted".</summary>
public sealed class TranslationHub(EngineHost host, VideoEngineHost video, ImageEngineHost image, ImageService images) : Hub
{
    public override async Task OnConnectedAsync()
    {
        await Clients.Caller.SendAsync("state", host.State);
        await Clients.Caller.SendAsync("videoState", video.State);
        await Clients.Caller.SendAsync("imageState", image.State);
        if (images.LastScreen is { } sc) await Clients.Caller.SendAsync("screen", sc);
        if (host.LastMetrics is { } m) await Clients.Caller.SendAsync("event", m);
        await base.OnConnectedAsync();
    }
}
