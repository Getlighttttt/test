using System.Security.Claims;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using WmsApi.Data;

namespace WmsApi.Controllers;

public record OptionalFeedbackRequest(int Rating, bool Consent, string? PolicyVersion);
public sealed class OptionalFeedbackRow
{
    public int Rating { get; set; }
    public string PolicyVersion { get; set; } = "";
    public DateTime ConsentedAt { get; set; }
}

[ApiController]
[Authorize(Roles = "Dispecer,Skladnik")]
[Route("api/privacy/feedback")]
public class PrivacyController(Db1Context db) : ControllerBase
{
    private const string PolicyVersion = "feedback-v1";
    private bool TryUserId(out int id) => int.TryParse(User.FindFirstValue(ClaimTypes.NameIdentifier), out id);

    [HttpGet]
    public async Task<IActionResult> Get(CancellationToken ct)
    {
        if (!TryUserId(out var id)) return Unauthorized();
        var row = await db.Database.SqlQuery<OptionalFeedbackRow>(
            $"""SELECT "Rating", "PolicyVersion", "ConsentedAt" FROM "OptionalFeedback" WHERE "UserId" = {id}""")
            .SingleOrDefaultAsync(ct);
        return Ok(new { policyVersion = PolicyVersion, feedback = row });
    }

    [HttpPut]
    public async Task<IActionResult> Save(OptionalFeedbackRequest request, CancellationToken ct)
    {
        if (!TryUserId(out var id)) return Unauthorized();
        if (!request.Consent || request.PolicyVersion != PolicyVersion)
            return BadRequest(new { message = "Explicit consent to the current feedback notice is required." });
        if (request.Rating is < 1 or > 5)
            return BadRequest(new { message = "Choose a rating from 1 to 5." });
        await db.Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO "OptionalFeedback" ("UserId", "Rating", "PolicyVersion", "ConsentedAt")
            VALUES ({id}, {request.Rating}, {PolicyVersion}, NOW())
            ON CONFLICT ("UserId") DO UPDATE SET
                "Rating" = EXCLUDED."Rating", "PolicyVersion" = EXCLUDED."PolicyVersion",
                "ConsentedAt" = EXCLUDED."ConsentedAt";
            """, ct);
        return Ok(new { message = "Feedback saved." });
    }

    [HttpDelete]
    public async Task<IActionResult> Withdraw(CancellationToken ct)
    {
        if (!TryUserId(out var id)) return Unauthorized();
        await db.Database.ExecuteSqlInterpolatedAsync(
            $"""DELETE FROM "OptionalFeedback" WHERE "UserId" = {id};""", ct);
        return Ok(new { message = "Consent withdrawn; saved feedback removed." });
    }
}
