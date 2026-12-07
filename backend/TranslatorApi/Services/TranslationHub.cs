using Microsoft.AspNetCore.SignalR;

namespace TranslatorApi.Services;

/// <summary>Hub realtime. Server → client:
/// Pipeline A: "state", "event" (src/draft/final/metrics), "settings";
/// Pipeline C: "videoState", "video", "cue", "videoDeleted".</summary>
public sealed class TranslationHub(EngineHost host, VideoEngineHost video) : Hub
{
    public override async Task OnConnectedAsync()
    {
        await Clients.Caller.SendAsync("state", host.State);
        await Clients.Caller.SendAsync("videoState", video.State);
        if (host.LastMetrics is { } m) await Clients.Caller.SendAsync("event", m);
        await base.OnConnectedAsync();
    }
}
