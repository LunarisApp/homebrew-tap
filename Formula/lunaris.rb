class Lunaris < Formula
  desc "Native Lunaris control plane CLI and MCP server"
  homepage "https://lunaris.app/"
  url "https://github.com/LunarisApp/lunaris/releases/download/v0.0.10/" \
      "lunaris-cli-0.0.10-universal-apple-darwin.zip"
  sha256 "19cc5579d89fb706b30f335e2256868dd45f68b1d061155ba4cd5529524e0014"
  license "MIT"

  depends_on macos: :ventura

  def install
    bin.install "lunaris"
    pkgshare.install "LICENSE", "THIRD-PARTY-LICENSES.txt"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/lunaris --version")
  end
end
